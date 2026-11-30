"""
函数一: 逻辑拆分器 — AND/OR 拆解
================================
从 logic_expr.py 提取。职责：归一化大小写 → 按 AND/OR 拆为子表达式列表。

AND 优先级高于 OR（类比乘法高于加法）：
  A>1 AND B>2 OR C>3  →  (A>1 AND B>2) OR C>3

分隔符规范（强制）：
  只认纯大写 " AND " / " OR " 和纯小写 " and " / " or "。
  混合大小写（And / aNd / oR）不识别。必须有空格包围。
"""

from __future__ import annotations

# 规范化的分隔符（内部统一用大写）
_AND_SEP = " AND "
_OR_SEP = " OR "


def normalize(expr: str) -> str:
    """归一化纯小写 and/or，但绝不改写引号或嵌套括号中的字面量。"""
    out: list[str] = []
    i = 0
    quote = ""
    escaped = False
    depth = 0
    while i < len(expr):
        ch = expr[i]
        if escaped:
            out.append(ch)
            escaped = False
            i += 1
            continue
        if ch == "\\":
            out.append(ch)
            escaped = True
            i += 1
            continue
        if quote:
            out.append(ch)
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch in "([":
            depth += 1
            out.append(ch)
            i += 1
            continue
        if ch in ")]":
            depth = max(0, depth - 1)
            out.append(ch)
            i += 1
            continue
        if depth == 0 and expr.startswith("and", i):
            before = expr[i - 1] if i else " "
            after = expr[i + 3] if i + 3 < len(expr) else " "
            if not (before.isalnum() or before == "_") and not (after.isalnum() or after == "_"):
                out.append("AND")
                i += 3
                continue
        if depth == 0 and expr.startswith("or", i):
            before = expr[i - 1] if i else " "
            after = expr[i + 2] if i + 2 < len(expr) else " "
            if not (before.isalnum() or before == "_") and not (after.isalnum() or after == "_"):
                out.append("OR")
                i += 2
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def split(expr: str, sep: str) -> list[str]:
    """仅在最外层按逻辑分隔符拆分，跳过引号和括号内内容。"""
    parts: list[str] = []
    start = 0
    i = 0
    quote = ""
    escaped = False
    depth = 0
    while i < len(expr):
        ch = expr[i]
        if escaped:
            escaped = False
            i += 1
            continue
        if ch == "\\":
            escaped = True
            i += 1
            continue
        if quote:
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
            i += 1
            continue
        if ch in "([":
            depth += 1
            i += 1
            continue
        if ch in ")]":
            depth = max(0, depth - 1)
            i += 1
            continue
        if depth == 0 and expr.startswith(sep, i):
            part = expr[start:i].strip()
            if part:
                parts.append(part)
            i += len(sep)
            start = i
            continue
        i += 1
    tail = expr[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def splitAtoms(expr: str) -> list[str]:
    """拆分复合逻辑表达式 → 扁平原子子句列表。
    先按 OR 拆，每组再按 AND 拆，全部扁平返回。"""
    r = normalize(expr.strip())
    parts: list[str] = []
    for or_part in split(r, _OR_SEP):
        if _AND_SEP in or_part:
            parts.extend(split(or_part, _AND_SEP))
        else:
            parts.append(or_part)
    return parts
