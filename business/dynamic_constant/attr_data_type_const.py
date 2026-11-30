"""
attr_data_type 字段类型编码常量
===============================
统一入口，全系统唯一，前后端一致。

编码规则：
    00 = TEXT     文本/字符串
    01 = INT      整数
    02 = FLOAT    浮点数
    03 = DATE     日期
    04 = DATETIME 日期时间
    05 = JSON     JSON

使用方式：
    from business.dynamic_constant.attr_data_type_const import (
        DATA_TYPE_CODES, DATA_TYPE_LABEL_CN, DATA_TYPE_DEFAULT,
        DATA_TYPE_TO_PYTHON,
    )
"""

# 默认值（新建字段时的 fallback）
DATA_TYPE_DEFAULT: str = "00"

# 编码 → 中文标签（前端 DATA_TYPE_LABEL 的 Py 侧对等体）
DATA_TYPE_LABEL_CN: dict[str, str] = {
    "00": "文本",
    "01": "整数",
    "02": "浮点数",
    "03": "日期",
    "04": "日期时间",
    "05": "JSON",
}

# 全部合法编码集合（用于校验）
DATA_TYPE_CODES: frozenset = frozenset(DATA_TYPE_LABEL_CN.keys())

# 编码 → Python type / 校验哨兵（graph_validate 用）
DATA_TYPE_TO_PYTHON: dict[str, type | str] = {
    "00": str, "01": int, "02": float,
    "03": "date", "04": "datetime", "05": "json",
}

# ═══════════════════════════════════════════════════
# 兼容旧值的别名映射（仅 graph_validate 容错用）
# ═══════════════════════════════════════════════════
_LEGACY_TYPE_MAP: dict[str, type | str] = {
    "VARCHAR": str, "STRING": str, "TEXT": str, "CHAR": str,
    "INTEGER": int, "INT": int, "BIGINT": int, "SMALLINT": int, "TINYINT": int,
    "FLOAT": float, "DOUBLE": float, "DECIMAL": float,
    "NUMBER": float, "REAL": float,
    "BOOLEAN": bool, "BOOL": bool,
    "DATE": "date", "DATETIME": "datetime", "TIMESTAMP": "datetime",
    "JSON": "json",
}

_LEGACY_LABEL_CN: dict[str, str] = {
    "VARCHAR": "字符串", "STRING": "字符串", "TEXT": "文本", "CHAR": "字符串",
    "INTEGER": "整数", "INT": "整数", "BIGINT": "整数",
    "SMALLINT": "整数", "TINYINT": "整数",
    "FLOAT": "浮点数", "DOUBLE": "浮点数", "DECIMAL": "浮点数",
    "NUMBER": "数字", "REAL": "浮点数",
    "BOOLEAN": "布尔值", "BOOL": "布尔值",
    "DATE": "日期", "DATETIME": "日期时间", "TIMESTAMP": "时间戳",
    "JSON": "JSON",
}


def get_python_type(data_type: str) -> type | str | None:
    """返回 data_type 编码对应的 Python type / 校验哨兵。

    先查新编码，查不到再查旧值别名。
    """
    return DATA_TYPE_TO_PYTHON.get(data_type) or _LEGACY_TYPE_MAP.get(data_type)


def get_label_cn(data_type: str) -> str:
    """返回 data_type 编码的中文标签。

    先查新编码，查不到再查旧值别名；都没有则返回原值本身。
    """
    return DATA_TYPE_LABEL_CN.get(data_type) or _LEGACY_LABEL_CN.get(data_type, data_type)


def get_complete_type_map() -> dict[str, type | str]:
    """返回合并后的完整类型映射表（新编码 + 旧别名），供 graph_validate 使用。"""
    return {**DATA_TYPE_TO_PYTHON, **_LEGACY_TYPE_MAP}


def get_complete_label_map() -> dict[str, str]:
    """返回合并后的完整中文标签表（新编码 + 旧别名），供 graph_validate 使用。"""
    return {**DATA_TYPE_LABEL_CN, **_LEGACY_LABEL_CN}
