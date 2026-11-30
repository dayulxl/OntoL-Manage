"""
属性引用模型 (PropertyRef)
==========================
包装 (节点别名, 属性名) 对，实现属性读写、比较运算、列表操作。

数据库交互代码禁止在此出现；所有列表/聚合方法返回结构化描述 dict，
由 core/builder.py 处理并追加 AST 节点。
"""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PropertyRef:
    """属性引用 — 纯数据对象，包装 (alias, prop) 对。

    比较运算符返回 Cypher 条件片段字符串。
    列表/聚合方法返回结构化操作描述，由 Builder 转换为 AST 节点。
    """

    alias: str
    prop: str

    # ── 比较运算符 ────────────────────────────────────────

    def __eq__(self, other: Any) -> str:  # type: ignore[override]
        if isinstance(other, str):
            return f"{self.alias}.{self.prop} = '{other}'"
        return f"{self.alias}.{self.prop} = {self._format(other)}"

    def __ne__(self, other: Any) -> str:  # type: ignore[override]
        if isinstance(other, str):
            return f"{self.alias}.{self.prop} <> '{other}'"
        return f"{self.alias}.{self.prop} <> {self._format(other)}"

    def __gt__(self, other: Any) -> str:
        return f"{self.alias}.{self.prop} > {self._format(other)}"

    def __lt__(self, other: Any) -> str:
        return f"{self.alias}.{self.prop} < {self._format(other)}"

    def __ge__(self, other: Any) -> str:
        return f"{self.alias}.{self.prop} >= {self._format(other)}"

    def __le__(self, other: Any) -> str:
        return f"{self.alias}.{self.prop} <= {self._format(other)}"

    # ── 类型表示 ──────────────────────────────────────────

    def __repr__(self) -> str:
        return f"PropertyRef({self.alias}.{self.prop})"

    # ── 列表属性操作 ──────────────────────────────────────

    def append(self, values: Any) -> dict:
        """追加元素到列表属性。返回操作描述 dict，由 Builder 转为 AST 节点。"""
        return {
            "op": "list_append",
            "alias": self.alias,
            "prop": self.prop,
            "values": values if isinstance(values, list) else [values],
        }

    def remove(self, values: Any) -> dict:
        """从列表属性移除元素。返回操作描述 dict。"""
        vals = values if isinstance(values, list) else [values]
        return {
            "op": "list_remove",
            "alias": self.alias,
            "prop": self.prop,
            "values": vals,
        }

    def clear(self) -> dict:
        """清空列表属性。返回操作描述 dict。"""
        return {
            "op": "list_clear",
            "alias": self.alias,
            "prop": self.prop,
        }

    def length(self) -> dict:
        """返回列表长度。返回结构化操作描述。"""
        return {
            "op": "list_length",
            "alias": self.alias,
            "prop": self.prop,
        }

    def contains(self, value: Any) -> dict:
        """检查列表是否包含元素。返回结构化操作描述。"""
        return {
            "op": "list_contains",
            "alias": self.alias,
            "prop": self.prop,
            "value": value,
        }

    # ── 索引 / 切片 ───────────────────────────────────────

    def __getitem__(self, key: int | slice) -> dict:
        """索引或切片访问列表属性。返回结构化操作描述。"""
        return {
            "op": "list_index",
            "alias": self.alias,
            "prop": self.prop,
            "key": key,
        }

    # ── 列表变换（lambda → LambOpNode，初版暂缓） ──────────

    # filter / map / reduce / sort / reverse 将在后续版本实现

    # ── 集合运算（初版暂缓） ────────────────────────────────

    # union / intersect / difference 将在后续版本实现

    # ── 聚合 ──────────────────────────────────────────────

    def sum(self) -> dict:
        return {"op": "agg", "execution": "sum", "alias": self.alias, "prop": self.prop}

    def avg(self) -> dict:
        return {"op": "agg", "execution": "avg", "alias": self.alias, "prop": self.prop}

    def max(self) -> dict:
        return {"op": "agg", "execution": "max", "alias": self.alias, "prop": self.prop}

    def min(self) -> dict:
        return {"op": "agg", "execution": "min", "alias": self.alias, "prop": self.prop}

    # ── 辅助 ──────────────────────────────────────────────

    @staticmethod
    def _format(value: Any) -> str:
        """Python 值 → Cypher 字面量表示。"""
        if isinstance(value, str):
            return f"'{value}'"
        if isinstance(value, bool):
            return str(value).lower()
        if value is None:
            return "null"
        return str(value)
