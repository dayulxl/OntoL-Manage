"""
DSL 语法校验器 (Syntax Validator)
=================================
在 DSL 表达式执行前进行语法校验，提前发现语法错误。
返回结构化校验结果，含错误位置和建议修复提示。

校验规则：
1. 括号平衡 — ( ) 和 [ ] 必须成对闭合
2. 引号闭合 — " 和 ' 必须成对闭合
3. 链首合法 — $n( / $e( / $r( / $( / $.method( 作为链首
4. 方法名合法 — 方法名在 19 个内置方法白名单中
5. 方法参数合法 — 方法调用传入正确数量的参数
6. 比较符合法 — 仅支持 > < >= <= = != 六种
7. 简单表达式格式 — key op value 或 hasProperty:key
8. 链尾比较符位置 — 比较符必须在链的最外层（不在括号内）

使用方式：
    from business.ontoL_languages_dsl.syntax_validator import validate, validateMany

    # 单个校验
    result = validate('$n("Person").filter("[age>18]").count()')
    # → {ok: True, errors: [], warnings: [...]}

    # 批量校验
    results = validateMany(['expr1', 'expr2', 'expr3'])
    # → [{ok, ...}, ...]
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# ── 链首正则: $n( / $e( / $r( / $( / $.method( ──
_HEAD_RE = re.compile(r'^\$([ner])?[(]')

# ── 当前节点引用: $.method(args) ──
_CURRENT_RE = re.compile(
    r'^\$\.(\w+)\s*[(]'
)

# ── 方法调用链: .method(args) 或 .method() ──
# 注意: 调用前已 strip 掉前导 '.'，所以不匹配前导点
_METHOD_RE = re.compile(r'^(\w+)[(]')

# ── 比较符 (双字符优先) ──
_CMP_RE = re.compile(r'!=|[><]=?|(?<![><!])=(?!=)')

# ── 引号检测 ──
_QUOTE_RE = re.compile(r'["\']')

# ── 19 个合法链式方法 ──
# (method, min_args, max_args, can_be_terminal, requires_current_node)
_METHODS: dict[str, dict] = {
    "attr":     {"min": 0, "max": 2, "terminal": False, "current": True},
    "contains": {"min": 1, "max": 1, "terminal": True,  "current": True},
    "has":      {"min": 1, "max": 1, "terminal": True,  "current": True},
    "filter":   {"min": 1, "max": 1, "terminal": False, "current": True},
    "not_":     {"min": 0, "max": 1, "terminal": False, "current": True},
    "limit":    {"min": 1, "max": 1, "terminal": False, "current": False},
    "order_by": {"min": 1, "max": 1, "terminal": False, "current": False},
    "next_n":   {"min": 1, "max": 2, "terminal": False, "current": True},
    "next_r":   {"min": 1, "max": 1, "terminal": False, "current": True},
    "prev_n":   {"min": 1, "max": 2, "terminal": False, "current": True},
    "prev_r":   {"min": 1, "max": 1, "terminal": False, "current": True},
    "count":    {"min": 0, "max": 0, "terminal": True,  "current": True},
    "sum":      {"min": 1, "max": 1, "terminal": True,  "current": True},
    "avg":      {"min": 1, "max": 1, "terminal": True,  "current": True},
    "max":      {"min": 1, "max": 1, "terminal": True,  "current": True},
    "min":      {"min": 1, "max": 1, "terminal": True,  "current": True},
    "distinct": {"min": 1, "max": 1, "terminal": True,  "current": True},
    "collect":  {"min": 1, "max": 1, "terminal": True,  "current": True},
    "unwind":   {"min": 1, "max": 1, "terminal": True,  "current": True},
    "set":      {"min": 2, "max": 2, "terminal": False, "current": True},
    "remove":   {"min": 0, "max": 0, "terminal": True,  "current": False},
    "detach":   {"min": 0, "max": 0, "terminal": True,  "current": False},
    "empty":    {"min": 0, "max": 0, "terminal": True,  "current": False},
}

# ── 别名 (兼容旧名) ──
_METHOD_ALIASES: dict[str, str] = {
    "val": "attr",  # .val("key") 等效 .attr("key")
}


# ═══════════════════════════════════════════════════════════════════════════
# 结果模型
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class ValidationError:
    """语法校验错误。"""
    message: str                                # 人类可读错误描述
    position: int = -1                          # 错误在表达式中出现的近似字符位置
    suggestion: str = ""                        # 建议修复方案


@dataclass
class ValidationResult:
    """语法校验结果。"""
    ok: bool                                    # True=语法正确，False=有语法错误
    errors: list[ValidationError] = field(default_factory=list)    # 语法错误列表
    warnings: list[ValidationError] = field(default_factory=list)   # 警告列表（不阻断执行）


# ═══════════════════════════════════════════════════════════════════════════
# 公开 API
# ═══════════════════════════════════════════════════════════════════════════

def validate(expr: str) -> ValidationResult:
    """[FEAT] 校验单个 DSL 表达式的语法。

    Args:
        expr: DSL 表达式字符串

    Returns:
        ValidationResult: {ok, errors[], warnings[]}

    Examples:
        >>> validate('$n("Person").count()').ok
        True
        >>> validate('$n("Person").bad()').ok
        False
    """
    errors: list[ValidationError] = []
    warnings: list[ValidationError] = []

    s = expr.strip()
    if not s:
        errors.append(ValidationError(
            message="表达式为空",
            position=0,
            suggestion="输入有效的 DSL 表达式，如 $n(\"name\").attr(\"key\")",
        ))
        return ValidationResult(ok=False, errors=errors, warnings=warnings)

    # ── 1. 引号闭合校验 ──
    _check_quotes(s, errors)

    # ── 2. 括号平衡校验 ──
    _check_brackets(s, errors)

    # ── 3. 语言分类 → 按类型校验 ──
    from .lang_classifier import classify as _classify
    lang = _classify(s)

    if lang == "dsl_chained":
        _validate_chained(s, errors, warnings)
    elif lang == "simple":
        _validate_simple(s, errors)
    # cypher / func / rdfs / owl2 / swrl / shacl / rule 不做深层校验

    ok = len(errors) == 0
    return ValidationResult(ok=ok, errors=errors, warnings=warnings)


def validateMany(expressions: list[str]) -> list[ValidationResult]:
    """[FEAT] 批量校验多个 DSL 表达式。"""
    return [validate(e) for e in expressions]


# ═══════════════════════════════════════════════════════════════════════════
# 引号闭合
# ═══════════════════════════════════════════════════════════════════════════

def _check_quotes(s: str, errors: list[ValidationError]):
    """逐字符扫描校验引号是否成对闭合。"""
    # 引号状态变量
    quote = ''       # '' | '"' | "'"
    escaped = False  # 前一个字符是否为 \

    for i, ch in enumerate(s):
        if escaped:
            escaped = False
            continue
        if ch == '\\':
            escaped = True
            continue
        if quote:
            if ch == quote:
                quote = ''  # 引号闭合
            continue
        if ch in ('"', "'"):
            quote = ch

    if quote:
        errors.append(ValidationError(
            message=f"引号未闭合: 缺少结尾的 {quote}",
            position=len(s) - 1,
            suggestion=f"在表达式末尾添加 {quote} 以闭合引号",
        ))


# ═══════════════════════════════════════════════════════════════════════════
# 括号平衡
# ═══════════════════════════════════════════════════════════════════════════

def _check_brackets(s: str, errors: list[ValidationError]):
    """逐字符扫描校验 ( ) 和 [ ] 是否成对。"""
    # 括号栈: 存 (char, open_position)
    stack: list[tuple[str, int]] = []
    escaped = False
    quote = ''

    pairs = {')': '(', ']': '['}

    for i, ch in enumerate(s):
        if escaped:
            escaped = False
            continue
        if ch == '\\':
            escaped = True
            continue
        if quote:
            if ch == quote:
                quote = ''
            continue
        if ch in ('"', "'"):
            quote = ch
            continue

        if ch in ('(', '['):
            stack.append((ch, i))
        elif ch in (')', ']'):
            if not stack:
                errors.append(ValidationError(
                    message=f"多余的闭括号 '{ch}' — 前面找不到对应的开括号",
                    position=i,
                    suggestion="删除多余的闭括号，或补上缺失的开括号",
                ))
            else:
                open_ch, open_pos = stack.pop()
                expected_open = pairs[ch]
                if open_ch != expected_open:
                    errors.append(ValidationError(
                        message=(f"括号类型不匹配: 位置 {open_pos} 的 '{open_ch}' "
                                 f"期望 '{expected_open}'，但遇到 '{ch}'"),
                        position=i,
                        suggestion=f"将 '{open_ch}' 改为 '{expected_open}'，或确认括号嵌套正确",
                    ))

    # 栈里还有未闭合的开括号
    for open_ch, open_pos in stack:
        close_ch = ')' if open_ch == '(' else ']'
        errors.append(ValidationError(
            message=f"括号未闭合: 位置 {open_pos} 的 '{open_ch}' 缺少对应的 '{close_ch}'",
            position=open_pos,
            suggestion=f"在适当位置添加 '{close_ch}' 以闭合括号",
        ))


# ═══════════════════════════════════════════════════════════════════════════
# 链式 DSL 校验
# ═══════════════════════════════════════════════════════════════════════════

def _validate_chained(s: str, errors: list[ValidationError], warnings: list[ValidationError]):
    """校验 $n(...).method().method() 链式 DSL 表达式。"""

    # ── 3a. 校验链首 ──
    if _CURRENT_RE.match(s):
        # $.method(args) 当前节点引用
        _validate_current_node_chain(s, errors, warnings)
        return

    head_m = _HEAD_RE.match(s)
    if not head_m:
        errors.append(ValidationError(
            message="链首不合法: 必须以 $n( / $e( / $r( / $( / $.method( 开头",
            position=0,
            suggestion="链首格式: $n(\"name\") 查节点 / $e(\"R_TYPE\") 查边 / $.attr(\"key\") 当前节点",
        ))
        return

    prefix = head_m.group(1)  # 'n', 'e', 'r', or None
    is_edge = prefix in ('e', 'r')
    chain_kind = "节点" if not is_edge else "边"

    # ── 3b. 提取链首的 (...) 内容，跳过括号平衡 ──
    start = head_m.end()
    # 在括号平衡前，如果已经有错误就不继续
    if errors:
        return

    inner, end_idx = _extract_balanced_parens(s[start:])
    if inner is None:
        errors.append(ValidationError(
            message=f"{chain_kind}选择器 $n(...) 的括号未闭合",
            position=start,
            suggestion="补上闭括号 ')'",
        ))
        return

    # ── 3c. 校验链首内部 (选择器参数) ──
    # $n() 不能为空（$e() 可以）
    if not is_edge and not inner.strip():
        errors.append(ValidationError(
            message="$n() 不能为空 — 缺少选择器参数",
            position=start + 1,
            suggestion='$n("name") 按名称 / $n("#id") 按 ID / $n("[prop=val]") 按属性',
        ))

    # 校验选择器格式
    if inner.strip():
        _validate_selector_content(inner, chain_kind, start + 2, errors)

    # ── 3d. 方法链校验 ──
    remaining = s[start + end_idx + 1:]  # 切掉 $n(...)
    seen_terminal = False
    method_count = 0

    while remaining.strip():
        if not remaining.startswith("."):
            # 可能是比较符或者垃圾字符
            stripped_remaining = remaining.strip()
            if _CMP_RE.match(stripped_remaining):
                _validate_comparison_tail(stripped_remaining, s, len(s) - len(remaining), errors)
                break
            if stripped_remaining:
                errors.append(ValidationError(
                    message=f"意外的字符: '{stripped_remaining[:20]}' — 应为 .method(args) 或比较符",
                    position=len(s) - len(remaining),
                    suggestion="链式方法用 .method(args) 格式；比较符支持 > < >= <= = !=",
                ))
            break

        # 跳过开头的 "."
        remaining = remaining[1:]

        m = _METHOD_RE.match(remaining)
        if not m:
            # . 后跟的不是合法方法名
            bad = remaining[:20].split("(")[0] if "(" in remaining[:20] else remaining[:20]
            errors.append(ValidationError(
                message=f"非法的链式调用: .{bad}...",
                position=len(s) - len(remaining) - 1,
                suggestion="方法名必须为英文字母+下划线，如 .filter() / .attr() / .count()",
            ))
            break

        method_name = m.group(1)
        method_pos = len(s) - len(remaining) - 1  # -1 恢复前导 '.' 位置

        # 检查别名
        canonical = _METHOD_ALIASES.get(method_name, method_name)

        # ── 3e. 方法名校验 ──
        if canonical not in _METHODS:
            # 模糊匹配候选（Levenshtein 太复杂，直接列最相近的）
            candidates = _suggest_method(canonical)
            errors.append(ValidationError(
                message=f"未知方法: .{method_name}() — 不在 19 个内置方法中",
                position=method_pos,
                suggestion=f"是否想用 {', '.join(candidates[:3])}？" if candidates else (
                    f"合法方法: {', '.join(sorted(_METHODS.keys())[:8])}..."
                ),
            ))
            break

        method_spec = _METHODS[canonical]

        # ── 3f. 已见过 terminal 方法后不能再链 ──
        if seen_terminal:
            errors.append(ValidationError(
                message=f"不能再链式调用 .{method_name}() — 前一个方法是终态操作，已结束链",
                position=method_pos,
                suggestion=f"终态方法 (count/sum/avg/max/min/collect/remove/detach/empty) 必须在链末",
            ))
            break

        if method_spec["terminal"]:
            seen_terminal = True

        method_count += 1
        if method_count > 20:
            warnings.append(ValidationError(
                message=f"链式调用超过 20 个方法 ({method_count} 个)，性能可能下降",
                position=method_pos,
                suggestion="考虑拆分为多个表达式，或用中间变量缓存",
            ))

        # ── 3g. 参数校验 ──
        inner, paren_end = _extract_balanced_parens(remaining[m.end() - 1:])
        if inner is None:
            errors.append(ValidationError(
                message=f"方法 .{method_name}() 的括号未闭合",
                position=method_pos + len(method_name) + 1,
                suggestion="补上闭括号 ')'",
            ))
            break

        args = _parse_args_list(inner) if inner.strip() else []
        arg_count = len(args)
        if arg_count < method_spec["min"]:
            errors.append(ValidationError(
                message=f"方法 .{method_name}() 参数不足: 需要至少 {method_spec['min']} 个参数，传了 {arg_count} 个",
                position=method_pos,
                suggestion=f".{method_name}({_method_arg_example(canonical)})",
            ))
        elif arg_count > method_spec["max"]:
            errors.append(ValidationError(
                message=f"方法 .{method_name}() 参数过多: 最多 {method_spec['max']} 个参数，传了 {arg_count} 个",
                position=method_pos,
                suggestion=f".{method_name}({_method_arg_example(canonical)})",
            ))

        # 校验参数内容（filter/not_ 的参数应是 [conditions] 格式）
        if canonical in ("filter", "not_") and args:
            _validate_filter_arg(args[0], method_pos, errors)

        # 截断已处理的方法调用
        remaining = remaining[m.end() + paren_end:]

    # ── 3h. 如果还有剩余且不是比较符 → 报错 ──
    if remaining.strip() and not errors:
        stripped = remaining.strip()
        if _CMP_RE.match(stripped):
            _validate_comparison_tail(stripped, s, len(s) - len(remaining), errors)
        elif stripped:
            # 可能是多余的字符
            pass  # 已由上一个分支的 unexpected chars 处理


# ═══════════════════════════════════════════════════════════════════════════
# $ 当前节点引用校验
# ═══════════════════════════════════════════════════════════════════════════

def _validate_current_node_chain(s: str, errors: list[ValidationError], warnings: list[ValidationError]):
    """校验 $.method(args) 当前节点引用。"""
    m = _CURRENT_RE.match(s)
    if not m:
        return  # 不应该走到这里

    method_name = m.group(1)
    canonical = _METHOD_ALIASES.get(method_name, method_name)

    if canonical not in _METHODS:
        candidates = _suggest_method(canonical)
        errors.append(ValidationError(
            message=f"未知方法: $.{method_name}()",
            position=2,
            suggestion=f"是否想用 {', '.join(candidates[:3])}？" if candidates else "查看文档确认方法名",
        ))
        return

    method_spec = _METHODS[canonical]
    if not method_spec["current"]:
        errors.append(ValidationError(
            message=f"$.{method_name}() — 方法 '{method_name}' 不支持对当前节点使用",
            position=2,
            suggestion=f"当前节点仅支持: attr, contains, has, filter, not_, next_n, next_r, prev_n, prev_r, count, sum, avg, max, min, distinct, collect, unwind",
        ))
        return

    # 括号平衡提取参数
    start = m.end()
    inner, end_idx = _extract_balanced_parens(s[start:])
    if inner is None:
        errors.append(ValidationError(
            message=f"$.{method_name}(...) 的括号未闭合",
            position=start,
            suggestion="补上闭括号 ')'",
        ))
        return

    args = _parse_args_list(inner) if inner.strip() else []
    arg_count = len(args)
    if arg_count < method_spec["min"]:
        errors.append(ValidationError(
            message=f"$.{method_name}() 参数不足: 至少 {method_spec['min']} 个，传了 {arg_count} 个",
            position=2,
        ))
    elif arg_count > method_spec["max"]:
        errors.append(ValidationError(
            message=f"$.{method_name}() 参数过多: 最多 {method_spec['max']} 个，传了 {arg_count} 个",
            position=2,
        ))

    if canonical in ("filter", "not_") and args:
        _validate_filter_arg(args[0], 0, errors)

    # 链尾：支持 .method(args) 链式 或 比较符
    remaining = s[start + end_idx + 1:]
    if remaining.strip():
        if remaining.startswith("."):
            # $.method1().method2()... 链式 → 逐节校验
            _validate_current_chain_tail(remaining, s, len(s) - len(remaining), method_name, errors, warnings)
        elif _CMP_RE.match(remaining.strip()):
            _validate_comparison_tail(remaining.strip(), s, len(s) - len(remaining), errors)


def _validate_current_chain_tail(remaining: str, full_expr: str, base_pos: int,
                                  prev_method: str, errors: list, warnings: list):
    """校验 $.method1().method2().method3()... 链式调用尾部。"""
    pos = 0
    prev = prev_method

    while remaining.strip() and remaining.strip().startswith("."):
        # 去掉前导 '.'
        remaining = remaining[1:]; pos += 1

        m = _METHOD_RE.match(remaining)
        if not m:
            errors.append(ValidationError(
                message=f"非法链式调用: .{remaining[:20]}...",
                position=base_pos + pos,
                suggestion="链式方法格式: .method(args)",
            ))
            return

        method_name = m.group(1)
        canon = _METHOD_ALIASES.get(method_name, method_name)

        if canon not in _METHODS:
            candidates = _suggest_method(canon)
            errors.append(ValidationError(
                message=f"未知方法: .{method_name}()",
                position=base_pos + pos,
                suggestion=f"是否想用 {', '.join(candidates[:3])}？" if candidates else "",
            ))
            return

        # 参数校验
        inner, paren_end = _extract_balanced_parens(remaining[m.end() - 1:])
        if inner is None:
            errors.append(ValidationError(
                message=f".{method_name}() 括号未闭合",
                position=base_pos + pos + m.end(),
                suggestion="补上闭括号 ')'",
            ))
            return

        args = _parse_args_list(inner) if inner.strip() else []
        spec = _METHODS[canon]
        if len(args) < spec["min"]:
            errors.append(ValidationError(
                message=f".{method_name}() 参数不足: 至少 {spec['min']} 个，传了 {len(args)} 个",
                position=base_pos + pos,
            ))
        elif len(args) > spec["max"]:
            errors.append(ValidationError(
                message=f".{method_name}() 参数过多: 最多 {spec['max']} 个，传了 {len(args)} 个",
                position=base_pos + pos,
            ))

        prev = canon
        remaining = remaining[m.end() + paren_end:]
        pos += m.end() + paren_end

    # 最后可以有比较符
    if remaining.strip():
        if _CMP_RE.match(remaining.strip()):
            _validate_comparison_tail(remaining.strip(), full_expr, base_pos + pos, errors)


# ═══════════════════════════════════════════════════════════════════════════
# 简单表达式校验
# ═══════════════════════════════════════════════════════════════════════════

def _validate_simple(s: str, errors: list[ValidationError]):
    """校验简单表达式: hasProperty:key / contains:key,val1,... / key op value。"""
    # 复用运行时拆分器，避免引号和嵌套表达式在校验/执行阶段语义不一致。
    from .core.splitter import normalize as _normalize_logic, split as _split_logic
    normalized = _normalize_logic(s)
    if " AND " in normalized or " OR " in normalized:
        parts: list[str] = []
        for or_part in _split_logic(normalized, " OR "):
            parts.extend(_split_logic(or_part, " AND "))
        for part in parts:
            _validate_simple(part, errors)
        return

    # hasProperty:key
    if re.match(r"^hasProperty:\w+$", s):
        return  # 合法

    # contains:key,val1,val2,... — 属性值包含任一关键词
    if re.match(r"^contains:\w+,.+$", s):
        # 校验逗号后有至少一个非空白关键词
        rest = s.split(",", 1)[1] if "," in s else ""
        if not any(kw.strip() for kw in rest.split(",")):
            errors.append(ValidationError(
                message=f"contains: 缺少匹配关键词: '{s[:40]}'",
                position=0,
                suggestion="正确格式: contains:key,val1,val2,... (至少一个关键词)",
            ))
        return  # 合法

    # key op value
    m = re.match(r"^(\w+)\s*(!=|>=|<=|>|<|=)\s*(.+)$", s)
    if not m:
        errors.append(ValidationError(
            message=f"简单表达式格式错误: '{s[:40]}'",
            position=0,
            suggestion="正确格式: key op value (如 age>18, name=\"Alice\") 或 hasProperty:key 或 contains:key,val1,val2,...，子句间用 AND/OR 连接",
        ))
        return

    # 校验运算符合法性
    op = m.group(2)
    if op not in ('>', '<', '>=', '<=', '=', '!='):
        errors.append(ValidationError(
            message=f"不支持的比较运算符: '{op}'",
            position=m.start(2),
            suggestion="支持的运算符: > < >= <= = !=",
        ))

    # 校验右侧值（允许数字、引号字符串、属性引用）
    rhs = m.group(3).strip()
    if rhs.startswith('"') or rhs.startswith("'"):
        if not _is_quoted_closed(rhs):
            errors.append(ValidationError(
                message=f"引号未闭合: {rhs[:20]}...",
                position=m.start(3),
                suggestion="在字符串末尾补上对应的闭引号",
            ))


def _normalize_simple(s: str) -> str:
    """归一化逻辑操作符：纯小写 and/or → 大写 AND/OR。混合大小写不识别。"""
    import re as _re
    def _repl(m):
        word = m.group(0)
        if word == "and": return "AND"
        if word == "or": return "OR"
        return word
    return _re.sub(r'\band\b|\bor\b', _repl, s)


def _split_logical(s: str) -> list[str]:
    """拆分复合逻辑表达式为原子子句。
    先按 OR 拆 → 每组再按 AND 拆 → 全部扁平返回。
    输入应先经 _normalize_simple() 归一化。"""
    parts: list[str] = []
    # 先按 OR 拆
    for or_part in s.split(" OR "):
        or_part = or_part.strip()
        if not or_part:
            continue
        # 再按 AND 拆
        if " AND " in or_part:
            for and_part in or_part.split(" AND "):
                and_part = and_part.strip()
                if and_part:
                    parts.append(and_part)
        else:
            parts.append(or_part)
    return parts


# ═══════════════════════════════════════════════════════════════════════════
# 选择器内容校验
# ═══════════════════════════════════════════════════════════════════════════

def _validate_selector_content(inner: str, kind: str, base_pos: int, errors: list[ValidationError]):
    """校验 $n(...) / $e(...) 选择器内部参数格式。"""
    s = inner.strip()

    # ID: "#123"
    if s.startswith("#"):
        ids = s.split(",")
        for id_part in ids:
            id_part = id_part.strip()
            if not re.match(r'^#?\d+$', id_part):
                errors.append(ValidationError(
                    message=f"非法 ID 格式: '{id_part}' — ID 必须是纯数字",
                    position=base_pos,
                    suggestion='使用 #123 格式，多个用逗号分隔: "#123,#456"',
                ))
        return

    # 创建: "<Label>"
    if s.startswith("<") and s.endswith(">"):
        return  # 合法

    # 属性条件: "[prop=val]" / "[prop>N]"
    if s.startswith("["):
        # 用 parser 的正则验证格式
        from .utils.parser import parse_conditions
        try:
            conditions = parse_conditions(s, strict=True)
        except Exception:
            conditions = []
        if not conditions:
            errors.append(ValidationError(
                message=f"属性选择器格式错误: '{s[:30]}'",
                position=base_pos,
                suggestion="格式: [prop=val] 或 [prop>N]，多个条件并列: [prop1=val1][prop2>N]",
            ))
        return

    # 名字 + 属性混合: 'Person[name^="A"]'
    if "[" in s:
        label_part = s[:s.index("[")]
        rest = s[s.index("["):]
        from .utils.parser import parse_conditions
        try:
            conditions = parse_conditions(rest, strict=True)
        except Exception:
            conditions = []
        if not conditions:
            errors.append(ValidationError(
                message=f"混合选择器属性条件格式错误: '{rest[:20]}'",
                position=base_pos + len(label_part),
                suggestion="格式: Name[prop=val]",
            ))
        return

    # 纯名字: "Person" — 合法
    # 不做进一步校验


# ═══════════════════════════════════════════════════════════════════════════
# filter/not_ 参数校验
# ═══════════════════════════════════════════════════════════════════════════

def _validate_filter_arg(arg: str, base_pos: int, errors: list[ValidationError]):
    """校验 filter/not_ 的条件字符串参数格式。"""
    s = str(arg).strip()
    if not s.startswith("["):
        errors.append(ValidationError(
            message=f"filter/not_ 参数必须以 '[' 开头: '{s[:20]}'",
            position=base_pos,
            suggestion="格式: .filter('[prop>N]') 或 .not_('[prop=val]')",
        ))
        return
    if not s.endswith("]"):
        errors.append(ValidationError(
            message=f"filter/not_ 参数必须以 ']' 结尾: '{s[:20]}'",
            position=base_pos,
            suggestion="补上 ']'",
        ))
        return

    # 校验 [] 内不包含嵌套括号和引号内特殊字符
    inner = s[1:-1]  # 去掉外层 []
    if not inner.strip():
        errors.append(ValidationError(
            message="filter/not_ 条件不能为空",
            position=base_pos,
            suggestion="示例: [age>18] 或 [name=\"Alice\"]",
        ))


# ═══════════════════════════════════════════════════════════════════════════
# 链尾比较符校验
# ═══════════════════════════════════════════════════════════════════════════

def _validate_comparison_tail(tail: str, full_expr: str, base_pos: int, errors: list[ValidationError]):
    """校验链尾比较符表达式: > N / < N / = N / != N。"""
    s = tail.strip()
    m = _CMP_RE.match(s)
    if not m:
        return  # 不应到此

    op = m.group(0)
    rhs = s[m.end():].strip()

    if not rhs:
        errors.append(ValidationError(
            message=f"比较符 '{op}' 后面没有值",
            position=base_pos + m.end(),
            suggestion=f"比较符后需跟数字或字符串，如 {op} 700 或 {op} \"done\"",
        ))
        return

    # 校验右侧值的格式
    if rhs.startswith('"') or rhs.startswith("'"):
        if not _is_quoted_closed(rhs):
            errors.append(ValidationError(
                message=f"字符串引号未闭合: '{rhs[:20]}'",
                position=base_pos + m.end(),
                suggestion="补上结尾引号",
            ))


# ═══════════════════════════════════════════════════════════════════════════
# 辅助函数
# ═══════════════════════════════════════════════════════════════════════════

def _extract_balanced_parens(s: str) -> tuple[str | None, int]:
    """提取字符串中括号平衡匹配的内容。
    返回 (inner, 闭括号索引)。失败返回 (None, -1)。

    用于: $n(...) 链首内容提取 + .method(args) 参数提取。
    与 execute.py 不同：不要求 s[0]=='('，因为链首 $n( 已消费开括号。
    扫描逻辑：从位置 0 或第一个 '(' 开始，以深度计数匹配 ')'。

    两种模式:
      - 以 '(' 开头: 进入嵌套感知模式 (depth=1)
      - 不以 '(' 开头: 字符在已开启的括号内，找下一个无嵌套 ')'
    """
    if not s:
        return None, -1

    # 模式 1: 以 '(' 开头 → 标准嵌套括号扫描
    if s[0] == '(':
        depth = 1
        escaped = False
        quote = ''
        for i in range(1, len(s)):
            ch = s[i]
            if escaped:
                escaped = False; continue
            if ch == '\\':
                escaped = True; continue
            if quote:
                if ch == quote: quote = ''
                continue
            if ch in ('"', "'"):
                quote = ch; continue
            if ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
                if depth == 0:
                    return s[1:i], i
        return None, -1

    # 模式 2: 括号已打开，内容在 $n("Person") → 找下一层的 )
    # 在此模式下，遇到嵌套 '(' 进入 depth 计数，遇到 ')' 就退出
    depth = 1
    escaped = False
    quote = ''
    for i in range(len(s)):
        ch = s[i]
        if escaped:
            escaped = False; continue
        if ch == '\\':
            escaped = True; continue
        if quote:
            if ch == quote: quote = ''
            continue
        if ch in ('"', "'"):
            quote = ch; continue
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
            if depth == 0:
                return s[:i], i
    return None, -1


def _parse_args_list(inner: str) -> list:
    """解析方法参数字符串 → 参数列表（引号感知的逗号分割 + unquote）。

    规则:
      - 引号字符串 "x" 或 'x' → 去掉外围引号（字符串值）
      - 数字字面量 → 保留原样
      - 裸标识符 → 保留原样
    """
    if not inner.strip():
        return []
    args = []
    # 引号感知分割: 跳过引号内的逗号
    for a in re.findall(r'(?:"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|[^,]+)', inner):
        a = a.strip()
        if not a:
            continue
        # 去掉外围引号（字符串字面量）
        if len(a) >= 2:
            if (a[0] == '"' and a[-1] == '"') or (a[0] == "'" and a[-1] == "'"):
                a = a[1:-1]
        args.append(a)
    return args


def _is_quoted_closed(s: str) -> bool:
    """检查字符串的引号是否成对闭合（仅首尾）。"""
    if len(s) < 2:
        return False
    quote = s[0]
    if quote not in ('"', "'"):
        return True  # 不是引号字符串，不检查
    # 忽略转义，简单判断: 长度>=2 且末尾是同一引号
    return len(s) >= 2 and s[-1] == quote


def _suggest_method(name: str) -> list[str]:
    """根据输入模糊匹配最相近的方法名。用前缀+编辑距离简单启发式。"""
    candidates = list(_METHODS.keys()) + list(_METHOD_ALIASES.keys())
    suggestions = []

    # 前缀匹配优先
    for c in candidates:
        if c.startswith(name[:3]) and c not in suggestions:
            suggestions.append(c)

    # 包含匹配次之
    for c in candidates:
        if name in c and c not in suggestions:
            suggestions.append(c)

    # 返回去重后的前 3 个
    seen = set()
    result = []
    for s in suggestions:
        if s not in seen:
            seen.add(s)
            result.append(f".{s}()")
    return result[:3]


def _method_arg_example(method: str) -> str:
    """返回方法参数示例。"""
    examples = {
        "attr": '"key"',
        "filter": '"[prop>N]"',
        "not_": '"[prop=val]"',
        "limit": "10",
        "order_by": '"name DESC"',
        "next_n": '"R_CONTAINS"',
        "next_r": '"R_CONTAINS"',
        "prev_n": '"R_CONTAINS"',
        "prev_r": '"R_CONTAINS"',
        "sum": '"salary"',
        "avg": '"salary"',
        "max": '"salary"',
        "min": '"salary"',
        "distinct": '"department"',
        "collect": '"name"',
        "unwind": '"skills"',
    }
    return examples.get(method, "")
