"""
简单表达式求值（单一原子）
========================
直接从节点属性 JSON 取值比较，只处理单条表达式。
复合逻辑（AND/OR）由 core/splitter.py 与 core/aggregator.py 负责拆分与合并。

调用方统一走 lang_classifier.execute()，不直接调本模块。

DSL 返回值三字段规范
====================
每条 DSL 表达式执行后返回 DSLResult，对应写入三个字段：
  xxx     = 函数       — 如 num > 1
  xxx_msg = 中文返回值  — DSLResult.msg，如 "num不大于1，校验不通过"
  xxx_val = 程序运算值  — DSLResult.val，如 false
节点: precondition / precondition_val / precondition_msg
       execution    / execution_val    / execution_msg
边:   condition    / condition_val    / condition_msg
       execution    / execution_val    / execution_msg
"""

from __future__ import annotations

import ast
import re
from typing import Any

from .lang_classifier import DSLResult
from business.ontology.system_fields import field_key


def evaluate(expr: str, copy_props: dict) -> DSLResult:
    """评估单条简单表达式，返回 DSLResult。

    支持: hasProperty:key,
          contains:key,val1,val2,...  — 属性值包含任一关键词即 True
          key > N, key < N, key >= N, key <= N, key = value
    """
    r = expr.strip()
    if not r:
        return DSLResult(val=False, msg="空表达式", current=copy_props)

    # hasProperty:key — 属性是否存在
    if m := re.match(r"^hasProperty:(\w+)$", r):
        key = m.group(1)
        exists = field_key(copy_props, key) in copy_props
        return DSLResult(val=exists, msg=f"属性 {key} {'存在' if exists else '缺失'}", current=copy_props)

    # contains:key,val1,val2,... — 属性值包含任一关键词 (多关键词 OR)
    if m := re.match(r"^contains:(\w+),(.+)$", r):
        key = m.group(1)
        # 逗号分隔各关键词
        keywords = [kw.strip() for kw in m.group(2).split(",") if kw.strip()]
        if not keywords:
            return DSLResult(val=False, msg="contains 关键词为空", current=copy_props)
        # 属性不存在 → False
        prop_val = copy_props.get(field_key(copy_props, key))
        if prop_val is None:
            return DSLResult(val=False, msg=f"属性 {key} 不存在", current=copy_props)
        # 任一关键词包含于属性值 → True
        prop_str = str(prop_val)
        match = any(kw in prop_str for kw in keywords)
        return DSLResult(val=match, msg=f"属性 {key} {'包含' if match else '不包含'} [{','.join(keywords)}]", current=copy_props)

    # key op rhs
    m = re.match(r"^(\w+)\s*(!=|>=|<=|>|<|=)\s*(.+)$", r)
    if not m:
        return DSLResult(val=False, msg=f"无法解析: {r}", current=copy_props)

    key, op, right = m.group(1), m.group(2), m.group(3).strip()

    a = copy_props.get(field_key(copy_props, key))
    if a is None:
        return DSLResult(val=False, msg=f"属性 {key} 不存在", current=copy_props)

    # 右侧值解析
    b = _parse_rhs(right, copy_props)
    if b is None:
        return DSLResult(val=False, msg=f"无法解析右侧值: {right}", current=copy_props)

    # 等值/不等 — 字符串比较
    if op == "=":
        result = str(a).strip() == str(b).strip()
        _m = f"{key}等于{b}，校验通过" if result else f"{key}不等于{b}，校验不通过"
        return DSLResult(val=result, msg=_m, current=copy_props)
    if op == "!=":
        result = str(a).strip() != str(b).strip()
        _m = f"{key}不等于{b}，校验通过" if result else f"{key}等于{b}，校验不通过"
        return DSLResult(val=result, msg=_m, current=copy_props)

    # 大小比较 — 正则判数字再转换
    a_f = _numIfNumber(str(a).strip())
    b_f = _numIfNumber(str(b).strip())
    if a_f is not None and b_f is not None:
        if op == ">": result = a_f > b_f
        elif op == "<": result = a_f < b_f
        elif op == ">=": result = a_f >= b_f
        elif op == "<=": result = a_f <= b_f
        else: result = False
        _op_cn = {">": "大于", "<": "小于", ">=": "大于等于", "<=": "小于等于"}.get(op, op)
        _m = f"{key}{_op_cn}{b_f}，校验通过" if result else f"{key}不{_op_cn}{b_f}，校验不通过"
        return DSLResult(val=result, msg=_m, current=copy_props)

    return DSLResult(val=False, msg=f"{key}与{b}无法比较，校验不通过", current=copy_props)


# 纯数字正则（含负号）
_NUM_RE = re.compile(r'^-?\d+(?:\.\d+)?$')


def _numIfNumber(v: str) -> float | None:
    """正则判断纯数字字符串 → float，不是则返回 None。"""
    if _NUM_RE.match(v):
        return float(v)
    return None


def _parse_rhs(raw: str, props: dict) -> Any:
    """解析比较符右侧值。数字字面量 → float/int，引号字符串 → 去引号，属性引用 → 查值。JQ 风格：不接受裸字面量。"""
    raw = raw.strip()
    # 数字（包括负数）
    try:
        return ast.literal_eval(raw)
    except (ValueError, SyntaxError):
        pass
    if raw.replace(".", "", 1).replace("-", "", 1).isdigit() and raw.count(".") <= 1 and raw.count("-") <= 1:
        return float(raw) if "." in raw else int(raw)
    # 引号字符串 → 去引号
    if (raw.startswith('"') and raw.endswith('"')) or (raw.startswith("'") and raw.endswith("'")):
        return raw[1:-1]
    # 属性引用：查 props，找不到就当裸字符串字面量
    resolved = field_key(props, raw)
    if resolved in props:
        return props[resolved]
    return raw
