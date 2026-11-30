"""
工具函数 (Helpers)
==================
无状态的工具函数。禁止访问数据库或修改全局状态。

- 别名生成: n0, n1, n2 ...
- 参数名生成: p0, p1, p2 ...
- Cypher 字符串转义
- Python 值 → Cypher 字面量格式化
"""

from typing import Any


def next_alias(idx: int) -> str:
    """从索引生成节点别名。idx=0 → \"n0\", idx=1 → \"n1\"."""
    return f"n{idx}"


def next_rel_alias(idx: int) -> str:
    """从索引生成关系别名。idx=0 → \"r0\", idx=1 → \"r1\"."""
    return f"r{idx}"


def next_param(idx: int) -> str:
    """从索引生成参数名。idx=0 → \"$p0\", idx=1 → \"$p1\"."""
    return f"$p{idx}"


def escape_cypher_string(s: str) -> str:
    """转义字符串中的单引号和反斜杠，用于 Cypher 字面量。"""
    return s.replace("\\", "\\\\").replace("'", "\\'")


def format_cypher_value(value: Any) -> str:
    """Python 值 → Cypher 字面量字符串。"""
    if isinstance(value, str):
        return f"'{escape_cypher_string(value)}'"
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, list):
        items = ", ".join(format_cypher_value(v) for v in value)
        return f"[{items}]"
    return str(value)
