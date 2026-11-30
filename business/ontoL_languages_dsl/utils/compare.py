"""
类型转换 & 比较运算 — 纯工具函数
===============================
从 execute.py 提取，供 DSL 引擎和 _msg.py 共用。

DSL 类型强制规范：
  图节点属性值存储为字符串，比较运算前自动将纯数字字符串转为 int/float。
"""

from __future__ import annotations

import re
from typing import Any

# ── 纯数字正则（含负号）──
_NUM_RE = re.compile(r'^-?\d+(?:\.\d+)?$')

# ── 操作符 → 中文 ──
_OP_NAMES = {">": "大于", "<": "小于", ">=": "大于等于", "<=": "小于等于", "=": "等于", "!=": "不同于"}

# ── 本体字段 code → 中文名缓存 ──
_fieldNameCache: dict[str, str] = {}

# ── 节点 ID → name 缓存 ──
_nodeNameCache: dict[int, str] = {}


def fieldName(code: str) -> str:
    """查本体字段表 code → 中文名。查不到返回 code 本身。"""
    if not _fieldNameCache:
        from business.ontology import load_ontology_types
        types = load_ontology_types()
        for tid, tdef in types.items():
            for f in tdef.get("fields", []):
                c = f.get("code", "")
                n = f.get("name", c)
                if c and c not in _fieldNameCache:
                    _fieldNameCache[c] = n
    return _fieldNameCache.get(code, code)


def valDesc(val: Any) -> str:
    """结果值 → 中文。True→成立 False→不成立。"""
    if val is True: return "成立"
    if val is False: return "未成立"
    return str(val)


def opName(op: str) -> str:
    """操作符 → 中文语义。"""
    return _OP_NAMES.get(op, op)


async def nodeName(node_sf: int) -> str:
    """按 snowflake_id 查 Memgraph 取节点 name 属性，查不到返回 f'sf_id'。缓存最近查询。"""
    if node_sf in _nodeNameCache:
        return _nodeNameCache[node_sf]
    from business.reasoning.forward_reason.graph_ops import get_node
    node = await get_node(node_sf)
    name = node.get("props", {}).get("name", f"sf={node_sf}") if node else f"sf={node_sf}"
    _nodeNameCache[node_sf] = str(name)
    return _nodeNameCache[node_sf]


# ═══════════════════════════════════════════════════════════
# 类型转换
# ═══════════════════════════════════════════════════════════

def autoNumber(v: Any) -> Any:
    """纯数字字符串 → int/float，否则原样返回。

    DSL 类型强制规范：
    图节点属性值存储为字符串，比较运算前自动检测并转换为数字。
    支持: 正整数/负整数/正浮点/负浮点/科学计数法。
    """
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return v
        # 正负整数
        if s.isdigit():
            return int(s)
        if s.startswith("-") and s[1:].isdigit():
            return int(s)
        # 正负浮点
        if s.replace(".", "", 1).replace("-", "", 1).isdigit() and s.count(".") <= 1 and s.count("-") <= 1:
            if s.startswith("-") or "." in s:
                return float(s)
        # 科学计数法
        try:
            return float(s)
        except ValueError:
            pass
    return v


# ═══════════════════════════════════════════════════════════
# 安全数值转换
# ═══════════════════════════════════════════════════════════

def isNumber(v: str) -> float | None:
    """正则判断是否为纯数字字符串（整数/小数/负数），是则返回 float，否则返回 None。"""
    if _NUM_RE.match(v.strip()):
        return float(v.strip())
    return None


def safeNum(v: Any) -> float | None:
    """安全地转数值，失败返回 None。"""
    try:
        return float(v) if not isinstance(v, (int, float)) else float(v)
    except (ValueError, TypeError):
        return None


def safeNumStr(v: str) -> float | None:
    """安全转 float：已经是 int/float 直接转，字符串先 isNumber 判断再转。"""
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    n = isNumber(s)
    return float(s) if n is not None else None


def safeNumCmp(a, b, op: str) -> bool:
    """安全数值比较 ─ 字符串形式 a、b 转 float 后按 op 比较。"""
    try:
        af = float(str(a).strip()) if isinstance(a, str) else float(a)
        bf = float(str(b).strip()) if isinstance(b, str) else float(b)
        return (af > bf) if op == '>' else (af < bf) if op == '<' else (af >= bf) if op == '>=' else (af <= bf)
    except (ValueError, TypeError):
        return False


def safeStrCmp(a, b, op: str) -> bool:
    """安全字符串比较 ─ a、b 转字符串后按 op 比较。"""
    sa, sb = str(a).strip(), str(b).strip()
    if op == '=': return sa == sb
    if op == '!=': return sa != sb
    if op == '^=': return sa.startswith(sb)
    if op == '$=': return sa.endswith(sb)
    if op == '*=': return sb in sa
    if op == '~=':
        try:
            items = a if isinstance(a, (list, tuple)) else str(a).split(',')
            return sb in [str(x).strip() for x in items]
        except Exception:
            return False
    return False


# ═══════════════════════════════════════════════════════════
# 比较运算
# ═══════════════════════════════════════════════════════════

def compare(val: Any, op: str, rhs: Any) -> bool:
    """安全比较 — 正则判断数字再转换，不用 try/except。

    规则：
    0. list → any 语义：任一元素满足比较即 True
    1. None → False
    2. = / != → 字符串比较
    3. 大小比较 → isNumber 判断：任一边是数字→两边转 float 比较
       转失败返回 False；都不是数字→字符串比较
    """
    if val is None or rhs is None:
        return False

    # 列表 → any 语义：任一元素满足即 True
    if isinstance(val, list):
        for item in val:
            if compare(item, op, rhs):
                return True
        return False

    if op == "=":
        return str(val).strip() == str(rhs).strip()
    if op == "!=":
        return str(val).strip() != str(rhs).strip()

    # 大小比较 — 正则判数字
    a_str = str(val).strip() if not isinstance(val, (int, float)) else str(val)
    b_str = str(rhs).strip() if not isinstance(rhs, (int, float)) else str(rhs)
    a_num = isNumber(a_str)
    b_num = isNumber(b_str)

    # 任一边是数字 → 两边转 float 比较
    if a_num is not None or b_num is not None:
        a_f = a_num if a_num is not None else safeNumStr(a_str)
        b_f = b_num if b_num is not None else safeNumStr(b_str)
        if a_f is None or b_f is None:
            return False
        if op == ">": return a_f > b_f
        if op == ">=": return a_f >= b_f
        if op == "<": return a_f < b_f
        if op == "<=": return a_f <= b_f
        return False

    # 都不是数字 → 字符串比较
    if op == ">": return a_str > b_str
    if op == ">=": return a_str >= b_str
    if op == "<": return a_str < b_str
    if op == "<=": return a_str <= b_str
    return False


# ═══════════════════════════════════════════════════════════
# 终端操作
# ═══════════════════════════════════════════════════════════

def containsCheck(prop_val: Any, keywords: list[str]) -> bool:
    """检查属性值是否包含任一关键词（链式方法 $.contains 用）。"""
    if prop_val is None:
        return False
    prop_str = str(prop_val)
    return any(kw in prop_str for kw in keywords)
