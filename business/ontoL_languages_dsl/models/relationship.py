"""
关系模型 (Relationship)
=======================
图数据库中的关系（边）实体。通过 .next_r() 获取。

属性:
    alias:         边别名 (str, 如 "r1")
    type:          关系类型 (str, 如 "WORKS_AT")
    source_alias:  源节点别名 (str)
    target_alias:  目标节点别名 (str)
    properties:    边属性字典 (dict[str, Any])
    rel_id:        边 snowflake_id (int or None，非 Memgraph 原生 id(r))
"""

from dataclasses import dataclass, field


@dataclass
class Relationship:
    """图数据库关系（边）实体。"""

    alias: str
    type: str
    source_alias: str = ""
    target_alias: str = ""
    properties: dict = field(default_factory=dict)
    rel_id: int | None = None

    def to_cypher(self) -> str:
        """生成关系字面量表示（仅用于调试/日志）。"""
        return f"({self.source_alias})-[:{self.type}]->({self.target_alias})"

    def __repr__(self) -> str:
        return f"Relationship(alias={self.alias!r}, type={self.type!r})"
