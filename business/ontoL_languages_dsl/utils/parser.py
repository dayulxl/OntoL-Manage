"""
选择器解析器 (Parser)
=====================
将 OntoL_languages_dsl 选择器字符串解析为结构化 dict，供 Builder 构造 AST 节点。

约束:
- 只能解析字符串为结构化数据
- 禁止依赖 Context 或 Builder
- 返回值应能被 Builder 直接用来构造 ASTNode

支持的运算符:
- =   精确匹配    $('[name="Alice"]')
- !=  不等于      $('[name!="Alice"]')
- >  大于        $('[age>18]')
- <  小于        $('[age<18]')
- >= 大于等于    $('[age>=18]')
- <= 小于等于    $('[age<=18]')
- ^= 开头匹配    $('[name^="Al"]')
- $= 结尾匹配    $('[name$="ce"]')
- *= 包含子串    $('[name*="li"]')
- ~= 列表包含    $('[skills~="Python"]')
- 仅属性名       $('[email]')  → has property
"""

from __future__ import annotations

import re
from typing import Any

from ..exceptions import ParseError, InvalidSelectorError


# 正则: 属性名 运算符 值 (值可选: 带引号字符串 / 数值 / 布尔 / 裸字面量)
_CONDITION_RE = re.compile(
    r'\[(?P<prop>\w+)\s*'
    r'(?:(?P<op>=|!=|>=|<=|>|<|\^=|\$=|\*=|~=)\s*'
    r'(?P<value>'                      # 值部分
    r'"(?:[^"\\]|\\.)*"'               # 双引号字符串
    r"|'(?:[^'\\]|\\.)*'"              # 单引号字符串
    r'|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?'  # 数字
    r'|true|false|null'                # 布尔/null
    r'|[^\]\s]+'                       # 无引号字面量，如 Alice / 飞机1
    r'))?'                              # 值和运算符整体可选
    r'\]'
)


def _unquote(s: str) -> str:
    """去掉字符串包围的引号并反转义。"""
    if len(s) >= 2 and s[0] in ('"', "'") and s[-1] == s[0]:
        s = s[1:-1]
    return s.replace("\\'", "'").replace('\\"', '"')


def _parse_value(raw: str) -> Any:
    """将字符串值转为 Python 类型。"""
    raw = raw.strip()
    if raw.startswith(('"', "'")):
        return _unquote(raw)
    if raw == "true":
        return True
    if raw == "false":
        return False
    if raw == "null":
        return None
    try:
        return int(raw)
    except ValueError:
        pass
    try:
        return float(raw)
    except ValueError:
        pass
    return raw


def parse_condition(cond_str: str) -> dict:
    """解析单个条件字符串。

    '[name="Alice"]' → {'prop':'name', 'op':'=', 'value':'Alice'}
    '[age>18]'       → {'prop':'age', 'op':'>', 'value':18}
    '[email]'        → {'prop':'email', 'op':'exists', 'value':None}
    """
    m = _CONDITION_RE.fullmatch(cond_str.strip())
    if not m:
        raise ParseError(cond_str, "invalid condition syntax")

    prop = m.group("prop")
    op = m.group("op") or "exists"
    value = m.group("value")

    parsed_value = _parse_value(value) if value else None

    return {"prop": prop, "op": op, "value": parsed_value}


def parse_conditions(selector: str, *, strict: bool = False) -> list[dict]:
    """解析选择器字符串中的所有条件。

    '[name="Alice"][age>18]' → [
        {'prop':'name', 'op':'=', 'value':'Alice'},
        {'prop':'age', 'op':'>', 'value':18},
    ]
    """
    conditions: list[dict] = []
    pos = 0
    for m in _CONDITION_RE.finditer(selector):
        if strict and selector[pos:m.start()].strip():
            raise ParseError(selector, "unexpected text between selector conditions")
        prop = m.group("prop")
        op = m.group("op") or "exists"
        value = m.group("value")
        parsed_value = _parse_value(value) if value else None
        conditions.append({"prop": prop, "op": op, "value": parsed_value})
        pos = m.end()

    if strict and (not conditions or selector[pos:].strip()):
        raise ParseError(selector, "invalid selector syntax")
    return conditions


def parse_selector(*selectors: str) -> dict:
    """解析选择器，返回结构化描述。

    $("Person")              → {"type": "name", "value": "Person"}
    $("#123")                → {"type": "id", "values": ["123"]}
    $('[name="Alice"]')      → {"type": "prop", "conditions": [...]}
    $('<Person>', {props})   → {"type": "create", "label": "Person", "props": {...}}
    """
    if not selectors:
        return {"type": "empty"}

    first = selectors[0].strip()

    # ---- ID 选择器: "#123" ----
    if first.startswith("#"):
        ids = [s.lstrip("#") for s in selectors if s.strip().startswith("#")]
        if not ids:
            raise InvalidSelectorError(first)
        return {"type": "id", "values": ids}

    # ---- 创建: "<Label>" ----
    if first.startswith("<") and first.endswith(">"):
        label = first[1:-1]
        props = {}
        if len(selectors) > 1 and isinstance(selectors[1], dict):
            props = selectors[1]
        return {"type": "create", "label": label, "props": props}

    # ---- 属性选择器: '[prop=value]' ----
    if first.startswith("["):
        conditions = parse_conditions(first, strict=True)
        return {"type": "prop", "conditions": conditions}

    # ---- 名字选择器: "Person" ----
    # 检查是否包含属性条件 (混合名字+属性)
    if "[" in first:
        # "Person[name^='A'][active=true]"
        label_part = first[: first.index("[")]
        conditions = parse_conditions(first[first.index("["):], strict=True)
        return {"type": "name_prop", "name": label_part, "conditions": conditions}

    return {"type": "name", "value": first}
