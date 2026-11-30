"""
节点模型 (Node)
===============
图数据库中的节点实体。选择器返回的 JSON 描述对象。

属性:
    alias:      Cypher 别名 (str, 如 "n1")
    labels:     节点标签列表 (list[str])
    properties: 节点属性字典 (dict[str, Any])
    node_id:    节点 snowflake_id (int, $n("#ID") 查询结果，其他选择器为 None)
"""

from dataclasses import dataclass, field


@dataclass
class Node:
    """图数据库节点实体。"""

    alias: str
    labels: list[str] = field(default_factory=list)
    properties: dict = field(default_factory=dict)
    # snowflake_id，全系统唯一标识（非 Memgraph 原生 id(n)）
    node_id: int | None = None

    def to_cypher(self) -> str:
        """生成节点字面量表示（仅用于调试/日志）。"""
        labels_part = ":".join(self.labels) if self.labels else ""
        return f"({self.alias}{':' + labels_part if labels_part else ''})"

    def __repr__(self) -> str:
        return f"Node(alias={self.alias!r}, labels={self.labels!r})"
