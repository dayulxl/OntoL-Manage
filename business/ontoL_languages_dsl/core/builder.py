"""
链式构建器 (Builder)
====================
OntoL_languages_dsl 链式方法的具体实现。这是**唯一**允许包含链式方法的地方。

约束:
- 每个链式方法: fork → 构建 ASTNode → append → 返回新 Builder
- 禁止直接拼接 Cypher 字符串
- 禁止直接调用 engine.Executor
- 禁止返回 self（必须返回新 Builder）
"""

from __future__ import annotations

from typing import Any

from .context import Context
from ..models.property import PropertyRef
from ..utils.parser import parse_selector


class Builder:
    """OntoL_languages_dsl 链式查询构建器。

    每个链式方法返回新 Builder(new_ctx)，保证不可变性。
    Python 原生控制流 (if/for/def) 可以直接操作 Builder 对象。

    kind: 'node' → $n(...) 节点查询  |  'edge' → $e(...) 边查询
    """

    def __init__(self, ctx: Context | None = None, kind: str = "node"):
        self._ctx = ctx or Context()
        self._kind = kind                  # 'node' | 'edge'
        self._contains_kw: str | None = None  # .contains("k1,k2") 终端操作：关键词匹配
        self._has_key: str | None = None      # .has("key") 终端操作：属性存在性检查

    @property
    def ctx(self) -> Context:
        """只读暴露上下文（供 Executor 使用）。"""
        return self._ctx

    @property
    def kind(self) -> str:
        """只读暴露类型（供 Executor 使用）。"""
        return self._kind

    # ═══════════════════════════════════════════════════════════════
    # 内部工厂
    # ═══════════════════════════════════════════════════════════════

    def _build(self, ctx: Context) -> "Builder":
        """从 Context 创建新 Builder（继承 kind + 终端操作标记）。"""
        b = Builder(ctx, kind=self._kind)
        b._contains_kw = self._contains_kw  # 传播 .contains() 标记
        b._has_key = self._has_key          # 传播 .has() 标记
        return b

    # ═══════════════════════════════════════════════════════════════
    # 入口: $n(...) / $e(...)
    # ═══════════════════════════════════════════════════════════════

    def select(self, *selectors: Any) -> "Builder":
        """$n(*args) / $e(*args) 入口 — 根据选择器类型和 _kind 路由到对应的 AST 节点。"""
        if self._kind == "edge":
            return self._select_edge(*selectors)
        return self._select_node(*selectors)

    def _select_node(self, *selectors: Any) -> "Builder":
        """节点选择器路由。"""
        from ..ast.nodes import (
            MatchNode, MatchByIdNode, MatchByPropNode, CreateNode,
        )

        parsed = parse_selector(*selectors)
        selector_type = parsed["type"]

        if selector_type == "id":
            ctx = self._ctx.with_next_alias()
            node = MatchByIdNode(ids=parsed["values"], alias=ctx.alias)
            return self._build(ctx.append_ast_node(node))

        if selector_type == "create":
            ctx = self._ctx.with_next_alias()
            node = CreateNode(
                label=parsed["label"],
                alias=ctx.alias,
                props=parsed.get("props", {}),
            )
            return self._build(ctx.append_ast_node(node))

        if selector_type == "prop":
            ctx = self._ctx.with_next_alias()
            node = MatchByPropNode(
                conditions=parsed.get("conditions", []),
                alias=ctx.alias,
            )
            return self._build(ctx.append_ast_node(node))

        if selector_type == "name_prop":
            ctx = self._ctx.with_next_alias()
            match_node = MatchNode(name_val=parsed["name"], alias=ctx.alias)
            ctx2 = ctx.append_ast_node(match_node)
            filter_node = FilterNode(
                alias=ctx.alias,
                conditions=parsed.get("conditions", []),
            )
            return self._build(ctx2.append_ast_node(filter_node))

        if selector_type == "name":
            ctx = self._ctx.with_next_alias()
            node = MatchNode(name_val=parsed["value"], alias=ctx.alias)
            return self._build(ctx.append_ast_node(node))

        return self

    def _select_edge(self, *selectors: Any) -> "Builder":
        """边选择器路由。$e(*args) — 查询图数据库中的关系边。"""
        from ..ast.nodes import MatchEdgeNode, MatchEdgeByIdNode, MatchEdgeByPropNode

        if not selectors:
            # $e() 无参数 = 匹配所有边
            ctx = self._ctx.with_next_edge_alias()
            node = MatchEdgeNode(label="*", alias=ctx.alias)
            return self._build(ctx.append_ast_node(node))

        first = selectors[0].strip()

        # ID: $e("#123")
        if first.startswith("#"):
            ids = [s.lstrip("#") for s in selectors if s.strip().startswith("#")]
            ctx = self._ctx.with_next_edge_alias()
            node = MatchEdgeByIdNode(ids=ids, alias=ctx.alias)
            return self._build(ctx.append_ast_node(node))

        # 属性: $e('[confidence>0.8]')
        if first.startswith("["):
            from ..utils.parser import parse_conditions
            conditions = parse_conditions(first, strict=True)
            ctx = self._ctx.with_next_edge_alias()
            node = MatchEdgeByPropNode(conditions=conditions, alias=ctx.alias)
            return self._build(ctx.append_ast_node(node))

        # 通配: $e("*")
        if first == "*":
            ctx = self._ctx.with_next_edge_alias()
            node = MatchEdgeNode(label="*", alias=ctx.alias)
            return self._build(ctx.append_ast_node(node))

        # 关系类型 + 可选属性: $e("R_CONTAINS") / $e("R_CONTAINS[confidence>0.8]")
        if "[" in first:
            label_part = first[: first.index("[")]
            from ..utils.parser import parse_conditions
            conditions = parse_conditions(first[first.index("["):], strict=True)
            ctx = self._ctx.with_next_edge_alias()
            match_node = MatchEdgeNode(label=label_part, alias=ctx.alias)
            ctx2 = ctx.append_ast_node(match_node)
            filter_node = FilterNode(alias=ctx.alias, conditions=conditions)
            return self._build(ctx2.append_ast_node(filter_node))

        # 关系类型: $e("R_CONTAINS")
        ctx = self._ctx.with_next_edge_alias()
        node = MatchEdgeNode(label=first, alias=ctx.alias)
        return self._build(ctx.append_ast_node(node))

    def __call__(self, *args: Any, **kwargs: Any) -> "Builder":
        """使 $n / $e 可直接调用: $n("Person") / $e("R_CONTAINS")"""
        return self.select(*args)

    # ═══════════════════════════════════════════════════════════════
    # 过滤与排除
    # ═══════════════════════════════════════════════════════════════

    def filter(self, selector: str) -> "Builder":
        """过滤已选中对象。.filter('[age>18][salary>5000]')"""
        parsed = parse_selector(selector)
        conditions = parsed.get("conditions", [])
        node = FilterNode(alias=self._ctx.alias, conditions=conditions)
        return self._build(self._ctx.append_ast_node(node))

    def not_(self, selector: str) -> "Builder":
        """排除符合条件的对象。.not('[type="Manager"]')"""
        parsed = parse_selector(selector)
        conditions = parsed.get("conditions", [])
        node = NotNode(alias=self._ctx.alias, conditions=conditions)
        return self._build(self._ctx.append_ast_node(node))

    # ═══════════════════════════════════════════════════════════════
    # 遍历
    # ═══════════════════════════════════════════════════════════════

    def next_n(self, rel_type: str, rel_props: dict | None = None) -> "Builder":
        """沿关系找下游节点。.next_n("WORKS_AT")  .next_n("WORKS_AT", {"since":"2020"})"""
        ctx = self._ctx.with_next_alias()
        node = TraverseNode(
            rel_type=rel_type,
            source_alias=self._ctx.alias,
            target_alias=ctx.alias,
            rel_props=rel_props or {},
        )
        return self._build(ctx.append_ast_node(node))

    def next_r(self, rel_type: str) -> "Builder":
        """获取关系对象。.next_r("WORKS_AT")"""
        ctx = self._ctx.with_next_alias()
        rel_alias = f"r{ctx.alias_idx}"
        # 把当前焦点别名切到关系别名 r{idx}，让后续 RETURN/attr 返回关系而非节点
        ctx = ctx.with_alias(rel_alias)
        node = TraverseRelNode(
            rel_type=rel_type,
            source_alias=self._ctx.alias,
            rel_alias=rel_alias,
        )
        return self._build(ctx.append_ast_node(node))

    def prev_n(self, rel_type: str, rel_props: dict | None = None) -> "Builder":
        """沿入边找上游节点。.prev_n("WORKS_AT")  .prev_n("WORKS_AT", {"since":"2020"})"""
        ctx = self._ctx.with_next_alias()
        node = TraverseNode(
            rel_type=rel_type,
            source_alias=self._ctx.alias,
            target_alias=ctx.alias,
            rel_props=rel_props or {},
            direction="in",
        )
        return self._build(ctx.append_ast_node(node))

    def prev_r(self, rel_type: str) -> "Builder":
        """获取入边关系对象。.prev_r("WORKS_AT")"""
        ctx = self._ctx.with_next_alias()
        rel_alias = f"r{ctx.alias_idx}"
        # 把当前焦点别名切到关系别名 r{idx}，让后续 RETURN/attr 返回关系而非节点
        ctx = ctx.with_alias(rel_alias)
        node = TraverseRelNode(
            rel_type=rel_type,
            source_alias=self._ctx.alias,
            rel_alias=rel_alias,
            direction="in",
        )
        return self._build(ctx.append_ast_node(node))

    # ═══════════════════════════════════════════════════════════════
    # 删除
    # ═══════════════════════════════════════════════════════════════

    def remove(self) -> "Builder":
        """彻底删除节点及关联关系。.remove() → DETACH DELETE"""
        node = DeleteNode(alias=self._ctx.alias, detach=True)
        return self._build(self._ctx.append_ast_node(node))

    def detach(self) -> "Builder":
        """断开关系保留节点。.detach() → DELETE r"""
        node = RemoveRelNode(alias=self._ctx.alias)
        return self._build(self._ctx.append_ast_node(node))

    def empty(self) -> "Builder":
        """清空属性保留节点。.empty() → SET n = {}"""
        node = EmptyNode(alias=self._ctx.alias)
        return self._build(self._ctx.append_ast_node(node))

    # ═══════════════════════════════════════════════════════════════
    # 投影与返回
    # ═══════════════════════════════════════════════════════════════

    def val(self, *props: str) -> "Builder":
        """投影指定属性。.val("name","age") → RETURN n1.name, n1.age"""
        projections = list(props) if props else ["*"]
        node = ReturnNode(alias=self._ctx.alias, projections=projections)
        return self._build(self._ctx.append_ast_node(node).mark_return())

    def return_(self) -> "Builder":
        """标记 RETURN 已生成。链式调用的终态标记。"""
        # 如果还没有 RETURN，生成默认 RETURN
        if not self._ctx._has_return:
            node = ReturnNode(alias=self._ctx.alias, projections=["*"])
            return self._build(self._ctx.append_ast_node(node).mark_return())
        return self

    # ═══════════════════════════════════════════════════════════════
    # 控制子句
    # ═══════════════════════════════════════════════════════════════

    def limit(self, n: int) -> "Builder":
        """限制返回行数。.limit(10) → LIMIT 10"""
        node = LimitNode(n=n)
        return self._build(self._ctx.append_ast_node(node))

    def order_by(self, expr: str) -> "Builder":
        """排序。.order_by("name DESC") → ORDER BY n1.name DESC"""
        node = OrderByNode(expr=expr, alias=self._ctx.alias)
        return self._build(self._ctx.append_ast_node(node))

    # ═══════════════════════════════════════════════════════════════
    # 聚合 / 集合
    # ═══════════════════════════════════════════════════════════════

    def count(self) -> "Builder":
        """count(*)。.count() → count(n1)"""
        node = AggNode(func="count", alias=self._ctx.alias, prop="")
        return self._build(self._ctx.append_ast_node(node).mark_return())

    def sum(self, prop: str) -> "Builder":
        """sum(prop)。.sum("salary") → sum(n1.salary)"""
        node = AggNode(func="sum", alias=self._ctx.alias, prop=prop)
        return self._build(self._ctx.append_ast_node(node).mark_return())

    def avg(self, prop: str) -> "Builder":
        """avg(prop)。.avg("salary") → avg(n1.salary)"""
        node = AggNode(func="avg", alias=self._ctx.alias, prop=prop)
        return self._build(self._ctx.append_ast_node(node).mark_return())

    def max(self, prop: str) -> "Builder":
        """max(prop)。.max("salary") → max(n1.salary)"""
        node = AggNode(func="max", alias=self._ctx.alias, prop=prop)
        return self._build(self._ctx.append_ast_node(node).mark_return())

    def min(self, prop: str) -> "Builder":
        """min(prop)。.min("salary") → min(n1.salary)"""
        node = AggNode(func="min", alias=self._ctx.alias, prop=prop)
        return self._build(self._ctx.append_ast_node(node).mark_return())

    def to_cypher(self) -> str:
        """编译为 Cypher 字符串（预览）。"""
        from ..core.compiler import Compiler
        return Compiler().compile(self._ctx)

    async def execute(self) -> Any:
        """编译 → 执行 → 返回 list[dict]。"""
        from business.reasoning.forward_reason.graph_ops import run_cypher
        from ..core.compiler import Compiler
        cypher, params = Compiler().compile_with_params(self._ctx)
        if not cypher:
            return []
        result = await run_cypher(cypher, params)
        return result.get("records", [])

    def collect(self, prop: str) -> "Builder":
        """收集为列表。.collect("name") → collect(n1.name)"""
        node = CollectNode(alias=self._ctx.alias, prop=prop)
        return self._build(self._ctx.append_ast_node(node).mark_return())

    def unwind(self, prop: str) -> "Builder":
        """展开列表。.unwind("skills") → UNWIND n1.skills AS skill"""
        node = UnwindNode(alias=self._ctx.alias, prop=prop)
        return self._build(self._ctx.append_ast_node(node).mark_return())

    def distinct(self, prop: str) -> "Builder":
        """去重。.distinct("department") → DISTINCT n1.department"""
        node = DistinctNode(alias=self._ctx.alias, prop=prop)
        return self._build(self._ctx.append_ast_node(node).mark_return())

    # ═══════════════════════════════════════════════════════════════
    # 属性访问 (兼容旧语法)
    # ═══════════════════════════════════════════════════════════════

    def __getitem__(self, prop: str) -> PropertyRef:
        """读取属性引用。$("#123")["name"] → PropertyRef"""
        if prop == "*":
            return PropertyRef(alias=self._ctx.alias, prop="*")
        return PropertyRef(alias=self._ctx.alias, prop=prop)

    def __setitem__(self, prop: str, value: Any) -> "Builder":
        """属性赋值。$("#123")["name"] = "Alice" → 追加 SetPropNode"""
        node = SetPropNode(alias=self._ctx.alias, prop=prop, value=value)
        return self._build(self._ctx.append_ast_node(node).mark_return())

    # ═══════════════════════════════════════════════════════════════
    # 属性读写 (jQuery 风格)
    # ═══════════════════════════════════════════════════════════════

    def attr(self, prop: str, value: Any = None) -> "Builder":
        """读取/设置节点属性。
        .attr("href")      → RETURN n.href   (返回属性值)
        .attr("*")         → RETURN n        (返回全部属性)
        .attr("name","A")  → SET n.name='A'  (设置属性值)
        """
        if value is not None:
            node = SetPropNode(alias=self._ctx.alias, prop=prop, value=value)
            return self._build(self._ctx.append_ast_node(node).mark_return())
        projections = ["*"] if prop == "*" else [prop]
        node = ReturnNode(alias=self._ctx.alias, projections=projections)
        return self._build(self._ctx.append_ast_node(node).mark_return())

    def contains(self, kw: str) -> "Builder":
        """$n() 链终端：检查 .attr() 返回值是否包含任一关键词。
        .contains("v1,v2,v3") → 在上一步结果上执行子串匹配，返回 True/False。
        """
        self._contains_kw = kw
        # 若前面无投影（遍历后直接 .contains()），补默认 RETURN 让 Cypher 有返回
        return self.return_()

    def has(self, key: str) -> "Builder":
        """$n() 链终端：检查第一个结果节点是否包含指定属性键。
        .has("JACKET_DESIGN_PRESS") → 返回 True/False。
        """
        self._has_key = key
        # 若前面无投影（遍历后直接 .has()），补默认 RETURN 让 Cypher 有返回
        return self.return_()

    def __repr__(self) -> str:
        return f"OntoL_languages_dsl(alias={self._ctx.alias!r}, ast_nodes={len(self._ctx.ast_nodes)})"


# ═══════════════════════════════════════════════════════════════════
# 类型别名 — 延迟导入（放在文件末尾避免循环依赖）
# ═══════════════════════════════════════════════════════════════════

from ..ast.nodes import (  # noqa: E402
    MatchNode, MatchByIdNode, MatchByPropNode, CreateNode,
    FilterNode, NotNode,
    TraverseNode, TraverseRelNode,
    SetPropNode, ListOpNode,
    DeleteNode, EmptyNode, RemoveRelNode,
    ReturnNode, LimitNode, OrderByNode,
    AggNode, CollectNode, UnwindNode, DistinctNode,
)
