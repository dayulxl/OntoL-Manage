"""
AST 节点类型定义 (AST Nodes)
============================
OntoL_languages_dsl DSL 的中间表示。每个链式操作对应一个 AST 节点类型。

约束:
- 所有类继承 ASTNode
- 必须实现 accept(self, visitor) 方法
- 禁止包含任何 Cypher 字符串拼接逻辑
- 禁止包含 compile() 或 to_cypher() 方法
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class ASTNode(ABC):
    """AST 节点抽象基类。"""

    @abstractmethod
    def accept(self, visitor) -> str:
        """双分派入口 — 调用 visitor.visit_xxx(self)。"""
        ...


# ═══════════════════════════════════════════════════════════════════════════
# 匹配节点 (MATCH)
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class MatchNode(ASTNode):
    """按名字匹配节点。$("Person") → search_nodes("Person")"""

    name_val: str
    alias: str

    def accept(self, visitor) -> str:
        return visitor.visit_match_node(self)


@dataclass
class MatchByIdNode(ASTNode):
    """按 snowflake_id 匹配节点。$n("#123") → MATCH (n1) WHERE n1.snowflake_id=123"""

    ids: list[int | str]
    alias: str

    def accept(self, visitor) -> str:
        return visitor.visit_match_by_id_node(self)


@dataclass
class MatchByPropNode(ASTNode):
    """按属性条件匹配节点。$('[name="Alice"]') → MATCH (n1) WHERE n1.name='Alice'"""

    conditions: list[dict]
    alias: str

    def accept(self, visitor) -> str:
        return visitor.visit_match_by_prop_node(self)


# ═══════════════════════════════════════════════════════════════════════════
# 匹配边 (MATCH edge)
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class MatchEdgeNode(ASTNode):
    """按类型匹配边。$e("R_CONTAINS") → MATCH ()-[e1:R_CONTAINS]->()"""

    label: str               # 关系类型，* 表示任意
    alias: str               # e1, e2, ...

    def accept(self, visitor) -> str:
        return visitor.visit_match_edge_node(self)


@dataclass
class MatchEdgeByIdNode(ASTNode):
    """按 snowflake_id 匹配边。$e("#123") → MATCH ()-[e1]->() WHERE e1.snowflake_id=123"""

    ids: list[int | str]
    alias: str

    def accept(self, visitor) -> str:
        return visitor.visit_match_edge_by_id_node(self)


@dataclass
class MatchEdgeByPropNode(ASTNode):
    """按属性条件匹配边。$e('[confidence>0.8]') → MATCH ()-[e1]->() WHERE e1.confidence>0.8"""

    conditions: list[dict]
    alias: str

    def accept(self, visitor) -> str:
        return visitor.visit_match_edge_by_prop_node(self)


# ═══════════════════════════════════════════════════════════════════════════
# 创建节点 (CREATE)
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class CreateNode(ASTNode):
    """创建新节点。$('<Person>', {'name':'A'}) → CREATE (n1:Person {name:'A'})"""

    label: str
    alias: str
    props: dict = field(default_factory=dict)

    def accept(self, visitor) -> str:
        return visitor.visit_create_node(self)


# ═══════════════════════════════════════════════════════════════════════════
# 过滤节点 (WHERE)
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class FilterNode(ASTNode):
    """过滤条件。.filter('[age>18]') → WHERE age > 18"""

    alias: str
    conditions: list[dict] = field(default_factory=list)

    def accept(self, visitor) -> str:
        return visitor.visit_filter_node(self)


@dataclass
class NotNode(ASTNode):
    """排除条件。.not('[type="Manager"]') → WHERE NOT (type='Manager')"""

    alias: str
    conditions: list[dict] = field(default_factory=list)

    def accept(self, visitor) -> str:
        return visitor.visit_not_node(self)


# ═══════════════════════════════════════════════════════════════════════════
# 遍历节点 (MATCH traversal)
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class TraverseNode(ASTNode):
    """沿关系找下游节点。.next_n("WORKS_AT") → -[:WORKS_AT]->(n2)

    direction: "out" = 下游（出边, next_n）；"in" = 上游（入边, prev_n）。
    """

    rel_type: str
    source_alias: str
    target_alias: str
    rel_props: dict = field(default_factory=dict)
    direction: str = "out"

    def accept(self, visitor) -> str:
        return visitor.visit_traverse_node(self)


@dataclass
class TraverseRelNode(ASTNode):
    """获取关系对象本身。.next_r("WORKS_AT") → -[r1:WORKS_AT]->

    direction: "out" = 下游（出边, next_r）；"in" = 上游（入边, prev_r）。
    """

    rel_type: str
    source_alias: str
    rel_alias: str
    direction: str = "out"

    def accept(self, visitor) -> str:
        return visitor.visit_traverse_rel_node(self)


# ═══════════════════════════════════════════════════════════════════════════
# 属性操作 (SET / REMOVE)
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class SetPropNode(ASTNode):
    """属性赋值。node["name"]="Alice" → SET n1.name='Alice'"""

    alias: str
    prop: str
    value: Any

    def accept(self, visitor) -> str:
        return visitor.visit_set_prop_node(self)


@dataclass
class ListOpNode(ASTNode):
    """列表属性操作。node["skills"].append("Python")"""

    op: str                            # append | remove | clear
    alias: str
    prop: str
    values: list = field(default_factory=list)

    def accept(self, visitor) -> str:
        return visitor.visit_list_op_node(self)


# ═══════════════════════════════════════════════════════════════════════════
# 删除节点 (DELETE)
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class DeleteNode(ASTNode):
    """删除节点。.remove() → DETACH DELETE n1"""

    alias: str
    detach: bool = True

    def accept(self, visitor) -> str:
        return visitor.visit_delete_node(self)


@dataclass
class EmptyNode(ASTNode):
    """清空属性。.empty() → SET n1 = {}"""

    alias: str

    def accept(self, visitor) -> str:
        return visitor.visit_empty_node(self)


@dataclass
class RemoveRelNode(ASTNode):
    """断开关系。.detach() → DELETE r1"""

    alias: str

    def accept(self, visitor) -> str:
        return visitor.visit_remove_rel_node(self)


# ═══════════════════════════════════════════════════════════════════════════
# 投影 / 返回 (RETURN)
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class ReturnNode(ASTNode):
    """投影指定属性。.val("name","age") → RETURN n1.name, n1.age"""

    alias: str
    projections: list[str] = field(default_factory=list)

    def accept(self, visitor) -> str:
        return visitor.visit_return_node(self)


# ═══════════════════════════════════════════════════════════════════════════
# 控制子句 (LIMIT / ORDER BY / SKIP)
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class LimitNode(ASTNode):
    """限制返回行数。.limit(10) → LIMIT 10"""

    n: int

    def accept(self, visitor) -> str:
        return visitor.visit_limit_node(self)


@dataclass
class OrderByNode(ASTNode):
    """排序。.order_by("name DESC") → ORDER BY n1.name DESC"""

    expr: str
    alias: str = ""

    def accept(self, visitor) -> str:
        return visitor.visit_order_by_node(self)


# ═══════════════════════════════════════════════════════════════════════════
# 聚合 / 集合节点
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class AggNode(ASTNode):
    """聚合函数。.count() → count(n1)  /  .sum() → sum(n1.salary)"""

    func: str                           # count | sum | avg | max | min
    alias: str
    prop: str = ""                      # 空字符串表示 count(n1)

    def accept(self, visitor) -> str:
        return visitor.visit_agg_node(self)


@dataclass
class CollectNode(ASTNode):
    """收集为列表。.collect("name") → collect(n1.name)"""

    alias: str
    prop: str

    def accept(self, visitor) -> str:
        return visitor.visit_collect_node(self)


@dataclass
class UnwindNode(ASTNode):
    """展开列表。.unwind("skills") → UNWIND n1.skills AS skill"""

    alias: str
    prop: str

    def accept(self, visitor) -> str:
        return visitor.visit_unwind_node(self)


@dataclass
class DistinctNode(ASTNode):
    """去重。.distinct("department") → DISTINCT n1.department"""

    alias: str
    prop: str

    def accept(self, visitor) -> str:
        return visitor.visit_distinct_node(self)
