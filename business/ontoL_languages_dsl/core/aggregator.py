"""
函数三: 结果聚合器 — 布尔运算与语义拼接
=======================================
从 logic_expr.py 提取。职责：把各子表达式返回值按 AND/OR 拼接，合并为最终 DSLResult。

使用方式：
  from business.ontoL_languages_dsl.core.aggregator import asyncEvaluate
  result = await asyncEvaluate(expr, atom_fn)  # atom_fn → DSLResult
"""

from __future__ import annotations

from typing import Any

from .splitter import normalize, split

# 规范化的分隔符
_AND_SEP = " AND "
_OR_SEP = " OR "


def truthy(val: Any) -> bool:
    """统一判真：bool / list / dict / 数值 → True/False。"""
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.lower() not in ("false", "0", "no", "")
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, (list, tuple, set)):
        return len(val) > 0
    if isinstance(val, dict):
        return len(val) > 0
    return bool(val)


async def asyncEvaluate(expr: str, atom_fn):
    """异步 AND/OR 递归拆分 + 逐原子求值合并。atom_fn(atom) → DSLResult。

    流程：
    1. normalize() 大小写归一化
    2. 含 OR → 逐组递归：任一组 AND 全真即真（短路真）
    3. 含 AND → 逐原子：全真才真（短路假）
    4. 单原子 → atom_fn(atom)

    返回 DSLResult，val 由 AND/OR 聚合，msg/current 透传决胜原子的值。
    """
    from business.ontoL_languages_dsl.lang_classifier import DSLResult

    r = normalize(expr.strip())
    if not r:
        return DSLResult(val=False, msg="")

    # OR — 任一组 AND 全真即真
    if _OR_SEP in r:
        last: DSLResult | None = None
        for or_part in split(r, _OR_SEP):
            and_parts = split(or_part, _AND_SEP) if _AND_SEP in or_part else [or_part]
            all_true = True
            for atom in and_parts:
                result = await atom_fn(atom)
                last = result
                if not truthy(result.val):
                    all_true = False
                    break
            if all_true:
                result = last
                result.val = True
                return result
        # 全部失败：返回最后一个原子的结果，val 置 False
        if last is not None:
            last.val = False
            return last
        return DSLResult(val=False, msg="逻辑表达式 → 未成立")

    # AND — 全部为真才真
    if _AND_SEP in r:
        last: DSLResult | None = None
        for atom in split(r, _AND_SEP):
            result = await atom_fn(atom)
            last = result
            if not truthy(result.val):
                result.val = False
                return result
        # 全部通过：最后一个原子的 result，val 置 True
        if last is not None:
            last.val = True
            return last
        return DSLResult(val=True, msg="")

    # 单原子 — 直接透传
    return await atom_fn(r)
