"""
图数据校验与写入层
================
给大模型（LLM）用的安全图数据修改接口。修改前先过业务字段定义的约束校验，
只有校验通过才写入 Memgraph。校验失败则返回结构化的错误信息，
大模型可以根据返回信息修正后重试。

校验流程:
    1. 解析 ont_type + domain_code → 合并本体字段 + 业务实例模板字段
    2. 对每个要写入的字段, 按 data_type / required / length / check 逐项校验
    3. 全部字段通过 → 写入图数据库
    4. 任一字段未通过 → 返回结构化错误, 不写入, 大模型修正后重试

校验规则（按字段定义中的约束）:
    - attr_data_type:  类型校验 (VARCHAR/INTEGER/FLOAT/BOOLEAN/DATE/DATETIME/JSON)
    - attr_required:   必填校验 (值为空且无默认值时阻断)
    - attr_length:     长度校验 (字符串超过长度限制时报 warning)
    - check/check_val: 自定义校验表达式 (check 为空则跳过)

设计原则（宽容执行 v1.0）:
    - 没有字段模板 → 不做校验, 直接放行
    - 字段定义中没有约束 → 跳过该项校验
    - 校验不通过 → 不写入, 返回结构化错误（不静默兜底）

使用方式:
    from business.domain_model import validate_props, validate_and_update_node

    # 仅校验不写入
    result = validate_props("M_ENTITY", "GB/T_4754-4411", {"capacity": 600})
    if not result["valid"]:
        for err in result["errors"]:
            print(err["message"])

    # 校验 + 更新节点
    result = await validate_and_update_node(
        node_id=12345,
        props={"capacity": 600, "fuel_type": "coal"},
        ont_type="M_ENTITY",
        domain_code="GB/T_4754-4411",
    )

    # 校验 + 创建/合并节点（按 name 匹配合并）
    result = await validate_and_merge_node(
        name="华能某火力发电厂",
        props={"capacity": 600, "fuel_type": "coal"},
        ont_type="M_ENTITY",
        domain_code="GB/T_4754-4411",
    )
"""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from business.tool.dateUtils import DateUtils
from business.dynamic_constant.attr_data_type_const import (
    get_complete_type_map,
    get_complete_label_map,
)


# ═══════════════════════════════════════════════════════════════════════════
# 字段模板解析
# ═══════════════════════════════════════════════════════════════════════════

def _resolve_field_templates(ont_type: str, domain_code: str = "", feature_id: str = "") -> dict[str, dict]:
    """合并本体、领域及指定特征资产的字段模板。

    本体字段来自 ontol_model(attr_mapping='00') 继承链，
    业务字段来自 ontol_domain_attr 级联链。
    合并规则：领域覆盖本体，指定特征资产覆盖两者。

    Args:
        ont_type: 本体类型 code（如 "M_ENTITY", "M_BEHAVIOR"），空则只查 domain
        domain_code: 业务实例模板 code（如 "GB/T_4754-4411"），空则只查本体
        feature_id: 特征资产 ID；只有与 ont_type 匹配时应用其字段

    Returns:
        {field_code: {data_type, length, required, default, format, check, check_val, check_msg, ...}}
        无匹配模板时返回空 dict
    """
    from business.ontology import (
        get_inherited_fields, get_domain_inherited_fields,
        get_feature_inherited_fields, load_feature_types,
    )
    from business.domain_model.domain_service import get_domain_by_code

    # ── 本体字段：按 ont_type 查继承链 ──
    ont_fields: dict[str, dict] = {}
    if ont_type:
        ont_fields = get_inherited_fields(ont_type)

    # ── 业务实例模板字段：按 domain_code 匹配 ──
    domain_fields: dict[str, dict] = {}
    if domain_code:
        domain = get_domain_by_code(domain_code)
        if domain:
            domain_fields = get_domain_inherited_fields(domain["id"])

    # ── 合并：更具体的字段覆盖同 code 基础字段 ──
    feature_fields: dict[str, dict] = {}
    if feature_id:
        feature = load_feature_types().get(feature_id)
        if feature and (not ont_type or feature.get("ontol_model_id") == ont_type):
            feature_fields = get_feature_inherited_fields(feature_id)
            for code, field in feature_fields.items():
                base = domain_fields.get(code) or ont_fields.get(code)
                if base and not field.get("check"):
                    field = dict(field)
                    for key in ("check", "check_val", "check_msg"):
                        field[key] = base.get(key, "")
                    feature_fields[code] = field
    return {**ont_fields, **domain_fields, **feature_fields}


# ═══════════════════════════════════════════════════════════════════════════
# 数据类型映射
# ═══════════════════════════════════════════════════════════════════════════

# 从常量文件加载（attr_data_type_const.py 为系统唯一入口）
_TYPE_MAP: dict[str, type | str] = get_complete_type_map()
_TYPE_NAME_CN: dict[str, str] = get_complete_label_map()



# ═══════════════════════════════════════════════════════════════════════════
# 单字段校验
# ═══════════════════════════════════════════════════════════════════════════

def _validate_type(value: Any, data_type: str) -> tuple[bool, str]:
    """校验字段值的类型是否与定义一致。

    Args:
        value: 待校验的值（可能为字符串，图数据库所有属性值均为字符串存储）
        data_type: 字段定义的数据类型（如 "FLOAT", "INTEGER", "VARCHAR"）

    Returns:
        (通过?, 错误消息)
    """
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return True, ""  # 空值不校验类型，由 required 校验处理

    expected = _TYPE_MAP.get(data_type.upper())
    if expected is None:
        return True, ""  # 未知类型不校验

    # ── JSON 类型：尝试解析 ──
    if expected == "json":
        if isinstance(value, (dict, list)):
            return True, ""
        if isinstance(value, str):
            try:
                json.loads(value)
                return True, ""
            except json.JSONDecodeError:
                return False, f"值应为合法 JSON，实际为: {str(value)[:100]}"
        return False, f"值应为 JSON 对象/数组，实际类型为 {type(value).__name__}"

    # ── 日期类型：宽松校验格式 ──
    if expected == "date":
        if isinstance(value, str):
            # 宽松匹配常见日期格式: YYYY-MM-DD / YYYY/MM/DD / YYYYMMDD
            if re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}$", value.strip()):
                return True, ""
            if re.match(r"^\d{8}$", value.strip()):
                return True, ""
            return False, f"日期格式无效，期望 YYYY-MM-DD，实际为: {value}"
        return True, ""  # 非字符串不做日期校验

    if expected == "datetime":
        if isinstance(value, str):
            # 宽松匹配: YYYY-MM-DD HH:MM:SS 或 ISO 8601
            if re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}[ T]\d{1,2}:\d{1,2}", value.strip()):
                return True, ""
            if re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}$", value.strip()):
                return True, ""  # 纯日期也算通过
            return False, f"日期时间格式无效，期望 YYYY-MM-DD HH:MM:SS，实际为: {value}"
        if isinstance(value, (int, float)):
            return True, ""  # Unix 时间戳也算通过
        return True, ""

    # ── 布尔类型 ──
    if expected == bool:
        if isinstance(value, bool):
            return True, ""
        if isinstance(value, str):
            if value.strip().lower() in ("true", "false", "1", "0", "yes", "no"):
                return True, ""
            return False, f"布尔值无效，期望 true/false/1/0，实际为: {value}"
        if isinstance(value, int) and value in (0, 1):
            return True, ""
        return False, f"布尔值无效，实际类型为 {type(value).__name__}"

    # ── 数字类型 ──
    if expected in (int, float):
        # 图数据库所有属性都是字符串存储 (_auto_props 会转换纯数字字符串)
        if isinstance(value, (int, float)):
            # 已由 _auto_props 转换为数字
            if expected == int and isinstance(value, float):
                if value == int(value):
                    return True, ""  # 3.0 → 应接受
                return False, f"值应为整数，实际为浮点数 {value}"
            return True, ""
        if isinstance(value, str):
            s = value.strip()
            # 尝试转为数字
            try:
                num = float(s) if "." in s or "e" in s.lower() else int(s)
                if expected == int and isinstance(num, float) and num != int(num):
                    return False, f"值应为整数，实际为浮点数字符串 '{s}'"
                return True, ""
            except ValueError:
                return False, f"值应为{'整数' if expected == int else '数字'}，实际为: '{s}'"
        return False, f"值应为{'整数' if expected == int else '数字'}，实际类型为 {type(value).__name__}"

    # ── 字符串类型 ──
    if expected == str:
        # 任何值都可以当作字符串
        return True, ""

    return True, ""


def _validate_length(value: Any, length: str) -> tuple[bool, str]:
    """校验字符串长度（仅对字符串生效）。

    Args:
        value: 待校验的值
        length: 最大长度（字符串，空字符串表示不限制）

    Returns:
        (通过?, 警告消息)
    """
    if not length or not str(length).strip():
        return True, ""

    try:
        max_len = int(str(length).strip())
    except ValueError:
        return True, ""  # 无法解析的长度不做校验

    if isinstance(value, str) and len(value) > max_len:
        return False, f"字符串长度 {len(value)} 超过限制 {max_len}"

    return True, ""


def _validate_required(value: Any, required: str, default: str = "") -> tuple[bool, str]:
    """校验必填字段。

    Args:
        value: 待校验的值
        required: '1'=必填, '0'=非必填
        default: 默认值（有默认值时空值也算通过）

    Returns:
        (通过?, 错误消息)
    """
    if required != "1":
        return True, ""

    # 有默认值 → 空值会用默认值填充，不算缺失
    if default and str(default).strip():
        return True, ""

    # 判断值是否为空
    if value is None:
        return False, "必填字段不能为空"
    if isinstance(value, str) and value.strip() == "":
        return False, "必填字段不能为空字符串"

    return True, ""


def _validate_check(
    value: Any, check: str, check_val: str, field_name: str, all_props: dict,
) -> tuple[bool, str, str]:
    """执行自定义校验规则（check 表达式）。

    支持的 check 表达式格式:

        数值比较:  >0, <100, >=0, <=100, !=0, ==1
        枚举:      in:coal,gas,nuclear
        正则:      /pattern/
        范围:      between:1,100
        长度:      len:5, maxLen:255
        简单表达式: key>N（委托给 simple_expr.evaluate）

    Args:
        value: 当前字段值
        check: 校验表达式
        check_val: 期望返回值（空=只要 check 表达式为 True 即通过）
        field_name: 字段名（用于错误消息）
        all_props: 所有属性（用于简单表达式求值时的上下文）

    Returns:
        (通过?, 错误消息, 规则描述)
    """
    if not check or not str(check).strip():
        return True, "", ""

    expr = str(check).strip()
    val_str = str(value).strip() if value is not None else ""
    val_num = None

    # 尝试将 value 转为数字（用于数值比较）
    if val_str:
        try:
            val_num = float(val_str)
        except ValueError:
            pass

    # ── 格式1: 枚举 in:val1,val2,val3 ──
    if expr.startswith("in:"):
        allowed = {x.strip() for x in expr[3:].split(",")}
        if val_str not in allowed:
            return False, f"值 '{val_str}' 不在允许范围内: {allowed}", f"in:{expr[3:]}"
        return True, "", ""

    # ── 格式2: 正则 /pattern/ ──
    if expr.startswith("/") and expr.endswith("/"):
        pattern = expr[1:-1]
        try:
            if not re.search(pattern, val_str):
                return False, f"值 '{val_str}' 不匹配正则: {pattern}", f"regex:{pattern}"
        except re.error as e:
            # 正则语法错误 → 跳过校验，记录警告
            return True, "", ""
        return True, "", ""

    # ── 格式3: 范围 between:min,max ──
    if expr.startswith("between:"):
        parts = expr[8:].split(",")
        if len(parts) == 2 and val_num is not None:
            try:
                lo, hi = float(parts[0].strip()), float(parts[1].strip())
                if not (lo <= val_num <= hi):
                    return False, f"值 {val_num} 不在范围 [{lo}, {hi}] 内", f"between:[{lo},{hi}]"
            except ValueError:
                return True, "", ""
        return True, "", ""

    # ── 格式4: 长度 len:N / maxLen:N ──
    if m := re.match(r"^(?:len|maxLen):(\d+)$", expr):
        max_len = int(m.group(1))
        if len(val_str) > max_len:
            return False, f"字符串长度 {len(val_str)} 超过限制 {max_len}", f"maxLen:{max_len}"
        return True, "", ""

    # ── 格式5: 数值比较 >N / <N / >=N / <=N / ==N / !=N ──
    if m := re.match(r"^(>=|<=|!=|>|<|==)\s*(.+)$", expr):
        op, rhs_raw = m.group(1), m.group(2).strip()
        if val_num is not None:
            try:
                rhs_num = float(rhs_raw)
            except ValueError:
                return True, "", ""  # 无法解析右侧值则跳过
            if op == ">" and not (val_num > rhs_num):
                return False, f"值 {val_num} 应 > {rhs_num}", f">{rhs_num}"
            if op == "<" and not (val_num < rhs_num):
                return False, f"值 {val_num} 应 < {rhs_num}", f"<{rhs_num}"
            if op == ">=" and not (val_num >= rhs_num):
                return False, f"值 {val_num} 应 >= {rhs_num}", f">={rhs_num}"
            if op == "<=" and not (val_num <= rhs_num):
                return False, f"值 {val_num} 应 <= {rhs_num}", f"<={rhs_num}"
            if op == "==" and val_num != rhs_num:
                return False, f"值 {val_num} 应 == {rhs_num}", f"=={rhs_num}"
            if op == "!=" and val_num == rhs_num:
                return False, f"值 {val_num} 应 != {rhs_num}", f"!={rhs_num}"
            return True, "", ""
        # 字符串等值比较
        if op == "==" and val_str != rhs_raw:
            return False, f"值 '{val_str}' 应 == '{rhs_raw}'", f"=='{rhs_raw}'"
        if op == "!=" and val_str == rhs_raw:
            return False, f"值 '{val_str}' 应 != '{rhs_raw}'", f"!='{rhs_raw}'"
        return True, "", ""

    # ── 格式6: 简单表达式委托给 simple_expr ──
    # 格式为 "key op value"（如 "weight > 0"），其中 key 是另一个字段名
    try:
        from business.ontoL_languages_dsl.simple_expr import evaluate
        # 构建上下文：将 value 替换为 field_name=value 的映射
        ctx = dict(all_props)
        ctx[field_name] = value
        result = evaluate(expr, ctx)
        # 如果指定了 check_val，校验结果是否等于 check_val
        if check_val and str(check_val).strip():
            expected = str(check_val).strip()
            if str(result.val).strip() != expected:
                return False, f"校验表达式 '{expr}' 结果为 {result.val}，期望 {expected}", expr
        elif not result.val:
            return False, f"校验表达式 '{expr}' 不满足", expr
    except Exception:
        # 无法求值的表达式 → 跳过
        pass

    return True, "", ""


def validate_field_value(
    field_def: dict, value: Any, all_props: Optional[dict] = None,
) -> list[dict]:
    """校验单个字段值，返回所有不通过的校验项。

    对给定字段定义，逐项执行: type → required → length → check。
    每项不通过即记录一条 error/warning。

    Args:
        field_def: 字段定义 dict，含 {code, data_type, length, required, default, check, check_val, check_msg}
        value: 待校验的值
        all_props: 所有属性 dict（用于交叉字段校验如 check 表达式引用其他字段）

    Returns:
        [{level: "error"|"warning", field, value, rule, expected, message}]
        全部通过时返回空列表
    """
    issues: list[dict] = []
    field_name = field_def.get("name") or field_def.get("code", "")
    field_code = field_def.get("code", "")
    display_name = f"{field_code} ({field_name})" if field_name and field_name != field_code else field_code
    props_ctx = all_props or {}

    # ── 1. 类型校验 ──
    data_type = field_def.get("data_type", "")
    if data_type:
        ok, msg = _validate_type(value, data_type)
        if not ok:
            type_cn = _TYPE_NAME_CN.get(data_type.upper(), data_type)
            issues.append({
                "level": "error",
                "field": field_code,
                "field_name": field_name,
                "value": str(value)[:200] if value is not None else None,
                "rule": "type_mismatch",
                "expected": type_cn,
                "message": msg or f"字段 '{display_name}' 类型应为 {type_cn}",
            })

    # ── 2. 必填校验 ──
    required = field_def.get("required", "0")
    if required == "1":
        default = field_def.get("default", "")
        ok, msg = _validate_required(value, required, default)
        if not ok:
            issues.append({
                "level": "error",
                "field": field_code,
                "field_name": field_name,
                "value": str(value)[:200] if value is not None else None,
                "rule": "required",
                "expected": "必填",
                "message": msg or f"字段 '{display_name}' 为必填项",
            })

    # ── 3. 长度校验 ──
    length = field_def.get("length", "")
    if length:
        ok, msg = _validate_length(value, length)
        if not ok:
            issues.append({
                "level": "warning",
                "field": field_code,
                "field_name": field_name,
                "value": str(value)[:200] if value is not None else None,
                "rule": "length_exceeded",
                "expected": f"最大长度 {length}",
                "message": msg or f"字段 '{display_name}' 长度超过限制",
            })

    # ── 4. 自定义 check 校验 ──
    check = field_def.get("check", "")
    if check:
        check_val = field_def.get("check_val", "")
        check_msg = field_def.get("check_msg", "")
        ok, msg, rule_desc = _validate_check(value, check, check_val, field_code, props_ctx)
        if not ok:
            # check_msg 优先级最高
            final_msg = check_msg if check_msg else (msg or f"字段 '{display_name}' 校验不通过: {check}")
            issues.append({
                "level": "error",
                "field": field_code,
                "field_name": field_name,
                "value": str(value)[:200] if value is not None else None,
                "rule": f"check:{check}",
                "expected": check_val if check_val else rule_desc,
                "message": final_msg,
            })

    return issues


# ═══════════════════════════════════════════════════════════════════════════
# 批量校验
# ═══════════════════════════════════════════════════════════════════════════

def validate_props(
    ont_type: str,
    domain_code: str = "",
    props: Optional[dict] = None,
    *,
    strict: bool = False,
    feature_id: str = "",
) -> dict:
    """校验属性 dict 是否满足字段定义约束（仅校验，不写入图数据库）。

    根据 ont_type + domain_code 解析合并字段模板，对 props 中每个字段
    逐项执行类型/必填/长度/自定义规则校验。

    Args:
        ont_type: 本体类型 code（如 "M_ENTITY", "M_BEHAVIOR"）
        domain_code: 业务实例模板 code（如 "GB/T_4754-4411"），可选
        props: 待校验的属性 dict {field_code: value}
        strict: True=强制要求有字段模板（无模板时返回错误），False=无模板时放行
        feature_id: 特征资产 ID，可选

    Returns:
        {
            "valid": True/False,
            "stats": {"total": int, "passed": int, "failed": int, "warnings": int},
            "errors": [{level, field, field_name, value, rule, expected, message}],
            "warnings": [{level, field, field_name, value, rule, expected, message}],
            "field_count": int,           # 匹配到的字段模板数
            "ont_type": str, "domain_code": str,
        }

    大模型用法：先调此函数校验，根据 errors 修正值后再调 validate_and_* 写入。
    """
    props = props or {}

    # ── 解析字段模板 ──
    field_templates = _resolve_field_templates(ont_type, domain_code, feature_id)

    # ── 无模板时的处理 ──
    if not field_templates:
        if strict:
            return {
                "valid": False,
                "stats": {"total": len(props), "passed": 0, "failed": 1, "warnings": 0},
                "errors": [{
                    "level": "error", "field": "", "field_name": "",
                    "value": None, "rule": "no_template",
                    "expected": f"ont_type={ont_type}, domain_code={domain_code}",
                    "message": f"未找到字段模板定义（ont_type={ont_type}, domain_code={domain_code}），无法校验",
                }],
                "warnings": [],
                "field_count": 0,
                "ont_type": ont_type, "domain_code": domain_code,
            }
        # 宽容模式：无模板则放行所有字段
        return {
            "valid": True,
            "stats": {"total": len(props), "passed": len(props), "failed": 0, "warnings": 0},
            "errors": [],
            "warnings": [],
            "field_count": 0,
            "ont_type": ont_type, "domain_code": domain_code,
        }

    # ── 逐字段校验 ──
    all_errors: list[dict] = []
    all_warnings: list[dict] = []
    passed = 0
    failed = 0

    for field_code, value in props.items():
        field_def = field_templates.get(field_code)
        if field_def is None:
            # 字段不在模板定义中 → 宽容放行（无约束的字段不校验）
            passed += 1
            continue

        # 执行单字段校验
        issues = validate_field_value(field_def, value, props)
        has_error = False
        for issue in issues:
            if issue["level"] == "error":
                all_errors.append(issue)
                has_error = True
            else:
                all_warnings.append(issue)

        if has_error:
            failed += 1
        else:
            passed += 1

    return {
        "valid": len(all_errors) == 0,
        "stats": {
            "total": len(props),
            "passed": passed,
            "failed": failed,
            "warnings": len(all_warnings),
        },
        "errors": all_errors,
        "warnings": all_warnings,
        "field_count": len(field_templates),
        "ont_type": ont_type,
        "domain_code": domain_code,
    }


# ═══════════════════════════════════════════════════════════════════════════
# 校验 + 写入
# ═══════════════════════════════════════════════════════════════════════════

def _build_result(
    ok: bool, action: str, validation: dict,
    updated_fields: Optional[list[str]] = None,
    node_id: Optional[int] = None,
    node_name: Optional[str] = None,
) -> dict:
    """构建统一的返回结构。"""
    result: dict = {
        "ok": ok,
        "action": action,
        **validation,
    }
    if updated_fields is not None:
        result["updated_fields"] = updated_fields
    if node_id is not None:
        result["node_id"] = node_id
    if node_name is not None:
        result["node_name"] = node_name
    return result


async def validate_and_update_node(
    node_id: int,
    props: dict,
    ont_type: str,
    domain_code: str = "",
    *,
    skip_validation: bool = False,
) -> dict:
    """校验属性 → 通过后更新图节点（增量合并，不覆盖已有非空属性）。

    这是大模型修改图数据的主要入口。

    流程:
        1. validate_props() 校验 props
        2. 有 error → 返回 {ok: False, errors: [...]}，不写入
        3. 全部通过 → update_node_props() 写入 Memgraph

    Args:
        node_id: Memgraph 节点 snowflake_id
        props: 要修改的属性 dict {field_code: value}
        ont_type: 本体类型 code（如 "M_ENTITY"）
        domain_code: 业务实例模板 code，可选
        skip_validation: True=跳过校验直接写入（危险，仅供内部调用）

    Returns:
        {
            ok: True/False,
            action: "updated" / "skipped",
            node_id: int,
            errors: [...],           # 校验失败/写入失败
            warnings: [...],
            stats: {total, passed, failed, warnings},
            updated_fields: [...],   # 实际写入的字段 code 列表
        }
    """
    # ── 1. 查询节点，使用原始特征节点的稳定资产 ID 选择字段模板 ──
    from business.reasoning.forward_reason.graph_ops import get_node

    node = await get_node(node_id)
    if node is None:
        return _build_result(
            False, "skipped",
            {
                "valid": False,
                "stats": {"total": len(props), "passed": 0, "failed": 1, "warnings": 0},
                "errors": [{
                    "level": "error", "field": "", "field_name": "",
                    "value": None, "rule": "node_not_found",
                    "expected": f"有效的节点 ID",
                    "message": f"图节点不存在: sf={node_id}",
                }],
                "warnings": [],
                "field_count": 0,
                "ont_type": ont_type, "domain_code": domain_code,
            },
            node_id=node_id,
        )

    node_props = node.get("props", {})
    feature_id = ""
    template_id = node_props.get("template_id")
    if template_id and template_id == node_props.get("source_id"):
        from business.ontology import load_feature_types

        feature = load_feature_types().get(template_id)
        if feature and feature.get("ontol_model_id") == (node_props.get("ont_type") or ont_type):
            feature_id = template_id

    if not skip_validation:
        validation = validate_props(ont_type, domain_code, props, feature_id=feature_id)
        if not validation["valid"]:
            return _build_result(False, "skipped", validation, node_id=node_id)

    # ── 3. 写入 — 过滤空值，统计实际写入的字段 ──
    from business.reasoning.forward_reason.graph_ops import update_node_props

    clean = {k: v for k, v in (props or {}).items() if v is not None and v != ""}
    if not clean:
        return _build_result(
            True, "skipped",
            validate_props(ont_type, domain_code, {}, feature_id=feature_id),
            updated_fields=[], node_id=node_id,
        )

    # 写入前二次确认：比较哪些字段值实际有变化
    existing_props = node.get("props", {})
    changed_fields = [k for k, v in clean.items() if str(existing_props.get(k)) != str(v)]
    if not changed_fields:
        return _build_result(
            True, "skipped",
            validate_props(ont_type, domain_code, {}, feature_id=feature_id),
            updated_fields=[], node_id=node_id,
            node_name=existing_props.get("name", ""),
        )

    try:
        await update_node_props(node_id, clean)
    except Exception as e:
        return _build_result(
            False, "skipped",
            {
                "valid": False,
                "stats": {"total": len(props), "passed": 0, "failed": 1, "warnings": 0},
                "errors": [{
                    "level": "error", "field": "", "field_name": "",
                    "value": None, "rule": "graph_write_error",
                    "expected": "写入成功",
                    "message": f"图数据库写入失败: {str(e)}",
                }],
                "warnings": [],
                "field_count": 0,
                "ont_type": ont_type, "domain_code": domain_code,
            },
            node_id=node_id,
        )

    # ── 4. 返回结果 ──
    validation = validate_props(ont_type, domain_code, {}, feature_id=feature_id) if skip_validation else validation
    return _build_result(
        True, "updated", validation,
        updated_fields=changed_fields, node_id=node_id,
        node_name=existing_props.get("name", ""),
    )


async def validate_and_merge_node(
    name: str,
    props: dict,
    ont_type: str,
    domain_code: str = "",
    *,
    labels: Optional[list[str]] = None,
    skip_validation: bool = False,
    feature_id: str = "",
) -> dict:
    """校验属性 → 通过后 MERGE 图节点（按 name 匹配，存在则更新，不存在则创建）。

    适合大模型创建新节点或不确定节点是否已存在的场景。

    流程:
        1. validate_props() 校验 props
        2. 有 error → 返回 {ok: False, errors: [...]}，不写入
        3. 全部通过 → merge_node() MERGE 到 Memgraph

    Args:
        name: 节点 name（MERGE 匹配键）
        props: 节点属性 dict {field_code: value}
        ont_type: 本体类型 code（如 "M_ENTITY"）
        domain_code: 业务实例模板 code，可选
        labels: Memgraph Label 列表（如 ["Entity", "PowerPlant"]），可选
        skip_validation: True=跳过校验直接写入

    Returns:
        {
            ok: True/False,
            action: "created" / "updated" / "skipped",
            node_id: int,             # 写入后查到的 snowflake_id
            node_name: str,
            errors: [...],
            warnings: [...],
            stats: {total, passed, failed, warnings},
            updated_fields: [...],
        }
    """
    # ── 1. 校验 ──
    if not skip_validation:
        # name 也需要校验（属于 props 隐式必填项）
        all_props = {"name": name, **props}
        validation = validate_props(ont_type, domain_code, all_props, feature_id=feature_id)
        if not validation["valid"]:
            return _build_result(False, "skipped", validation, node_name=name)
    else:
        validation = validate_props(ont_type, domain_code, {}, feature_id=feature_id)

    # ── 2. 查节点是否已存在（判断 create vs update）──
    from business.reasoning.forward_reason.graph_ops import search_nodes_by_names

    existing = await search_nodes_by_names([name])
    is_new = name not in existing

    # ── 3. 写入 ──
    from business.reasoning.forward_reason.graph_ops import merge_node

    # 将 domain_code 写入图节点 domain 属性
    props["domain"] = domain_code or ""

    try:
        await merge_node(name, props, ont_type, labels)
    except Exception as e:
        return _build_result(
            False, "skipped",
            {
                "valid": False,
                "stats": {"total": len(props), "passed": 0, "failed": 1, "warnings": 0},
                "errors": [{
                    "level": "error", "field": "", "field_name": "",
                    "value": None, "rule": "graph_write_error",
                    "expected": "写入成功",
                    "message": f"图数据库 MERGE 失败: {str(e)}",
                }],
                "warnings": [],
                "field_count": 0,
                "ont_type": ont_type, "domain_code": domain_code,
            },
            node_name=name,
        )

    # ── 4. 查写入后的节点 ID ──
    node_id = None
    try:
        refreshed = await search_nodes_by_names([name])
        if name in refreshed:
            node_id = refreshed[name]["node_id"]
    except Exception:
        pass

    # ── 5. 统计实际变更的字段 ──
    existing_props = existing.get(name, {}).get("props", {}) if not is_new else {}
    changed_fields = [
        k for k, v in props.items()
        if k not in existing_props or str(existing_props[k]) != str(v)
    ] if not is_new else list(props.keys())

    return _build_result(
        True, "created" if is_new else "updated", validation,
        updated_fields=changed_fields, node_id=node_id, node_name=name,
    )


# ═══════════════════════════════════════════════════════════════════════════
# 便捷函数 — 给大模型调用的高层 API
# ═══════════════════════════════════════════════════════════════════════════

async def validate_and_update_node_by_name(
    node_name: str,
    props: dict,
    ont_type: str,
    domain_code: str = "",
    *,
    create_if_missing: bool = False,
    labels: Optional[list[str]] = None,
) -> dict:
    """按节点 name 查找 → 校验 → 更新（或创建）。

    先按 name 在图数据库中查找节点:
      - 找到 → 校验 props → 更新节点
      - 未找到 + create_if_missing=True → 校验 props → 创建节点
      - 未找到 + create_if_missing=False → 返回错误

    这是给大模型用的最友好接口：大模型只需要知道节点 name 和要改的属性。

    Args:
        node_name: 节点 name（图数据库中的 n.name）
        props: 要修改/设置的属性
        ont_type: 本体类型
        domain_code: 业务实例模板 code
        create_if_missing: 节点不存在时是否自动创建
        labels: 创建时使用的 Label 列表

    Returns:
        同 validate_and_update_node 或 validate_and_merge_node 的返回结构
    """
    from business.reasoning.forward_reason.graph_ops import search_nodes_by_names

    # ── 查节点 ──
    existing = await search_nodes_by_names([node_name])
    if node_name in existing:
        node_id = existing[node_name]["node_id"]
        # 如果未提供 ont_type，从现有节点属性中推断
        effective_ont_type = ont_type or existing[node_name]["props"].get("ont_type", "")
        return await validate_and_update_node(node_id, props, effective_ont_type, domain_code)

    # ── 节点不存在 ──
    if not create_if_missing:
        return _build_result(
            False, "skipped",
            {
                "valid": False,
                "stats": {"total": len(props), "passed": 0, "failed": 1, "warnings": 0},
                "errors": [{
                    "level": "error", "field": "", "field_name": "",
                    "value": None, "rule": "node_not_found",
                    "expected": f"存在的节点 name 或 create_if_missing=true",
                    "message": f"图节点不存在: name='{node_name}'。设置 create_if_missing=true 可自动创建",
                }],
                "warnings": [],
                "field_count": 0,
                "ont_type": ont_type, "domain_code": domain_code,
            },
            node_name=node_name,
        )

    # ── 自动创建 ──
    return await validate_and_merge_node(node_name, props, ont_type, domain_code, labels=labels)


def get_field_templates(ont_type: str, domain_code: str = "") -> dict:
    """获取指定类型的字段校验模板（供大模型查看可用字段及约束）。

    大模型在修改数据前可以先调用此函数，了解有哪些字段、
    各自的类型/必填/约束规则，然后生成符合要求的数据。

    Args:
        ont_type: 本体类型 code
        domain_code: 业务实例模板 code，可选

    Returns:
        {
            "ont_type": str,
            "domain_code": str,
            "field_count": int,
            "fields": [
                {
                    "code": "capacity", "name": "装机容量",
                    "data_type": "FLOAT", "required": "0",
                    "length": "", "default": "",
                    "check": ">0", "check_val": "", "check_msg": "装机容量必须大于0",
                },
                ...
            ],
        }
    """
    templates = _resolve_field_templates(ont_type, domain_code)
    fields = [
        {
            "code": code,
            "name": fdef.get("name", ""),
            "data_type": fdef.get("data_type", ""),
            "required": fdef.get("required", "0"),
            "length": fdef.get("length", ""),
            "default": fdef.get("default", ""),
            "check": fdef.get("check", ""),
            "check_val": fdef.get("check_val", ""),
            "check_msg": fdef.get("check_msg", ""),
            "desc": fdef.get("desc", ""),
        }
        for code, fdef in templates.items()
    ]
    return {
        "ont_type": ont_type,
        "domain_code": domain_code,
        "field_count": len(fields),
        "fields": fields,
    }


# ═══════════════════════════════════════════════════════════════════════════
# 批量创建图实体（内部 Python 调用）
# ═══════════════════════════════════════════════════════════════════════════

async def _resolveCodeConfig(domainCode: str) -> str | None:
    """根据 domain_code 查找绑定的编码规则 ID。"""
    from infrastructure.db.db_driver import get_driver

    domain = get_driver().fetchone_sync(
        "SELECT id FROM ontol_domain_model WHERE code=? AND delete_flag='0' LIMIT 1",
        (domainCode,),
    )
    if not domain:
        return None

    rel = get_driver().fetchone_sync(
        "SELECT code_config_id FROM ontol_code_config_relation "
        "WHERE model_id=? AND code_config_relation_type='00' AND delete_flag='0' LIMIT 1",
        (domain["id"],),
    )
    return rel["code_config_id"] if rel else None


async def batch_create_entities(entities: list[dict]) -> dict:
    """批量校验 + 编码生成 + 创建图节点。

    每项 entity 的字段定义由它的 domain_code 解析 ontol_domain_attr 查得。
    校验规则: 有这个属性就校验, 没有就不校验。
    编码生成: 若 domain_code 绑定了 ontol_code_config，自动生成 name/code。

    Args:
        entities: [
            {
                "name":        "节点名称",          # 可选（有编码规则时可自动生成）
                "props":       {"capacity": 600},    # 节点属性
                "ont_type":    "M_ENTITY",           # 本体类型 code
                "domain_code": "VESSEL",             # 业务模板 code（查字段定义）
                "labels":      ["Entity"],           # Label 列表，可选
            },
            ...
        ]

    Returns:
        {
            "ok":      True/False,
            "total":   3,
            "created": 3,
            "items":   [{ok, name, code, action, node_id, errors, warnings}, ...],
        }
    """
    items: list[dict] = []
    created = 0

    for ent in entities:
        name = ent.get("name", "")
        props = dict(ent.get("props") or {})
        ont_type = ent.get("ont_type", "")
        domain_code = ent.get("domain_code", "")
        labels = ent.get("labels")

        # ── 编码生成：有绑定规则 → 用编码规则；没绑定 → 用雪花ID ──
        generated_code = ""
        code_config_id = await _resolveCodeConfig(domain_code) if domain_code else None
        if code_config_id:
            try:
                from business.codeConfig import generateOne
                generated_code = generateOne(code_config_id)
            except ValueError:
                pass
        # 没绑定编码规则 → 用雪花ID作为 code
        if not generated_code:
            from business.tool.snowflake import SnowflakeGenerator
            generated_code = str(SnowflakeGenerator(worker_id=1, datacenter_id=1).next_id())
        props.setdefault("code", generated_code)
        if not name:
            name = f"{domain_code}-{generated_code}" if domain_code else generated_code

        if not name:
            items.append({
                "ok": False, "name": "", "code": "", "action": "skipped",
                "errors": [{"field": "name", "message": "name 为必填"}],
            })
            continue

        result = await validate_and_merge_node(
            name=name, props=props, ont_type=ont_type,
            domain_code=domain_code, labels=labels,
        )
        item = {
            "ok": result["ok"],
            "name": name,
            "code": generated_code or props.get("code", ""),
            "action": result.get("action", "skipped"),
            "node_id": result.get("node_id"),
            "errors": result.get("errors", []),
            "warnings": result.get("warnings", []),
            "updated_fields": result.get("updated_fields", []),
        }
        if result["ok"]:
            created += 1
        items.append(item)

    return {
        "ok": created == len(entities),
        "total": len(entities),
        "created": created,
        "items": items,
    }
