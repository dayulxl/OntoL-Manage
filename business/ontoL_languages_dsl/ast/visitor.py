"""
Cypher 访问者 (CypherVisitor)
=============================
访问者模式实现：将 AST 节点列表逐一编译为 Cypher 字符串。

职责:
- 每个 visit_<NodeType> 方法返回 str (Cypher 片段)
- 同类节点合并（MATCH 行合并、WHERE 条件合并）
- 禁止修改 AST 结构（修改属于 Optimizer 职责）

合并策略:
- 所有 MATCH 行收集到一个 list，最后统一输出
- 所有 WHERE 条件收集到一个 list，最后统一输出（AND 连接）
- RETURN / LIMIT / ORDER BY 等控制子句在最后按顺序输出
"""

from __future__ import annotations

from typing import Any

from ..utils.helpers import escape_cypher_string, format_cypher_value


class CypherVisitor:
    """Cypher 代码生成访问者。

    遍历 AST 节点列表，将每个节点编译为 Cypher 片段。
    通过 _matches / _wheres 等内部状态实现跨节点合并。
    """

    def __init__(self, copy_version: str = "") -> None:
        self._matches: list[str] = []         # MATCH 行收集
        self._wheres: list[str] = []           # WHERE 条件收集
        self._with_clauses: list[str] = []     # WITH / SET 子句
        self._returns: list[str] = []          # RETURN 投影
        self._order_by: str = ""               # ORDER BY
        self._limit: str = ""                  # LIMIT
        self._params: dict[str, Any] = {}      # 参数化值, key=$p0...
        self._param_idx: int = 0
        self._copy_version = copy_version
        self._scoped_aliases: set[str] = set()

    @property
    def params(self) -> dict[str, Any]:
        return dict(self._params)

    # ── 参数化 ──────────────────────────────────────────────

    def _next_param(self, value: Any) -> str:
        """生成下一个参数名并存入 _params。"""
        name = f"p{self._param_idx}"
        self._param_idx += 1
        self._params[name] = value
        return f"${name}"

    @staticmethod
    def _property_ref(alias: str, prop: str) -> str:
        return f"{alias}.{prop}"

    def _scope_alias(self, alias: str) -> None:
        """Constrain a matched node or relationship to the active graph space."""
        if not alias or alias in self._scoped_aliases:
            return
        self._scoped_aliases.add(alias)
        if self._copy_version:
            self._wheres.append(f"{alias}.copy_version = {self._next_param(self._copy_version)}")
        else:
            self._wheres.append(f"({alias}.copy_version IS NULL OR {alias}.copy_version = '')")

    # ── 条件渲染 ────────────────────────────────────────────

    def _render_condition(self, cond: dict, alias: str = "n") -> str:
        """将条件 dict 渲染为 Cypher WHERE 片段。

        {'prop':'name', 'op':'=', 'value':'Alice'} → n.name = 'Alice'
        """
        prop = cond.get("prop", "")
        op = cond.get("op", "=")
        value = cond.get("value")
        node_ref = self._property_ref(alias, prop) if prop else alias

        if op == "=":
            return f"{node_ref} = {format_cypher_value(value)}" if value is not None else f"{node_ref} IS NULL"
        elif op == "!=" or op == "<>":
            return f"{node_ref} <> {format_cypher_value(value)}" if value is not None else f"{node_ref} IS NOT NULL"
        elif op == ">":
            return f"{node_ref} > {format_cypher_value(value)}"
        elif op == "<":
            return f"{node_ref} < {format_cypher_value(value)}"
        elif op == ">=":
            return f"{node_ref} >= {format_cypher_value(value)}"
        elif op == "<=":
            return f"{node_ref} <= {format_cypher_value(value)}"
        elif op == "^=":
            return f"{node_ref} STARTS WITH {format_cypher_value(value)}"
        elif op == "$=":
            return f"{node_ref} ENDS WITH {format_cypher_value(value)}"
        elif op == "*=":
            return f"{node_ref} CONTAINS {format_cypher_value(value)}"
        elif op == "~=":
            return f"{format_cypher_value(value)} IN {node_ref}"
        elif op == "exists":
            return f"{node_ref} IS NOT NULL"
        return f"{node_ref} = {format_cypher_value(value)}"

    # ── accept 调度 ─────────────────────────────────────────

    def visit(self, nodes: list) -> str:
        """遍历 AST 节点列表，返回完整 Cypher 字符串。"""
        for node in nodes:
            node.accept(self)
        return self._assemble()

    def _assemble(self) -> str:
        """将所有收集的片段组装为完整 Cypher 语句。"""
        parts: list[str] = []

        # MATCH 行
        if self._matches:
            parts.extend(self._matches)
        else:
            # 没有任何 MATCH 可能是纯 SET 操作，先生成一个空的
            pass

        # WHERE 条件
        if self._wheres:
            parts.append("WHERE " + " AND ".join(self._wheres))

        # WITH / SET 子句
        if self._with_clauses:
            parts.extend(self._with_clauses)

        # RETURN
        if self._returns:
            parts.extend(self._returns)

        # ORDER BY
        if self._order_by:
            parts.append(self._order_by)

        # LIMIT
        if self._limit:
            parts.append(self._limit)

        return "\n".join(parts)

    # ── visit_* 方法 ────────────────────────────────────────

    def visit_match_node(self, node) -> str:
        """MATCH (n) WHERE n.name/code/ont_type CONTAINS 'kw' — 匹配 search_nodes 的模糊搜索。"""
        self._matches.append(f"MATCH ({node.alias})")
        self._scope_alias(node.alias)
        # name_val 模糊匹配（code/name/ont_type 三字段，与 graph_ops.search_nodes 一致）
        kw = format_cypher_value(node.name_val)
        self._wheres.append(
            f"(({node.alias}.code IS NOT NULL AND {node.alias}.code CONTAINS {kw}) "
            f"OR ({node.alias}.name IS NOT NULL AND {node.alias}.name CONTAINS {kw}) "
            f"OR ({node.alias}.ont_type IS NOT NULL AND {node.alias}.ont_type CONTAINS {kw}))"
        )
        return ""  # 返回空，由 _assemble 统一输出

    def visit_match_by_id_node(self, node) -> str:
        """MATCH (n1) WHERE n1.snowflake_id = 123"""
        self._matches.append(f"MATCH ({node.alias})")
        self._scope_alias(node.alias)
        ids = node.ids
        if len(ids) == 1:
            if self._copy_version:
                self._wheres.append(
                    f"(toString({node.alias}.snowflake_id) = toString({ids[0]}) "
                    f"OR toString({node.alias}.source_id) = toString({ids[0]}))"
                )
            else:
                self._wheres.append(f"{node.alias}.snowflake_id = {ids[0]}")
        else:
            id_list = ", ".join(str(i) for i in ids)
            if self._copy_version:
                copy_id_list = ", ".join(format_cypher_value(str(i)) for i in ids)
                self._wheres.append(
                    f"(toString({node.alias}.snowflake_id) IN [{copy_id_list}] "
                    f"OR toString({node.alias}.source_id) IN [{copy_id_list}])"
                )
            else:
                self._wheres.append(f"{node.alias}.snowflake_id IN [{id_list}]")
        return ""

    def visit_match_by_prop_node(self, node) -> str:
        """MATCH (n1) WHERE n1.name = 'Alice' [AND n1.age = 30]"""
        self._matches.append(f"MATCH ({node.alias})")
        self._scope_alias(node.alias)
        for cond in node.conditions:
            self._wheres.append(self._render_condition(cond, node.alias))
        return ""

    def visit_match_edge_node(self, node) -> str:
        """MATCH ()-[e1:R_CONTAINS]->()"""
        if node.label == "*":
            self._matches.append(f"MATCH ()-[{node.alias}]->()")
        else:
            self._matches.append(f"MATCH ()-[{node.alias}:{node.label}]->()")
        self._scope_alias(node.alias)
        return ""

    def visit_match_edge_by_id_node(self, node) -> str:
        """MATCH ()-[e1]->() WHERE e1.snowflake_id = 123"""
        self._matches.append(f"MATCH ()-[{node.alias}]->()")
        self._scope_alias(node.alias)
        ids = node.ids
        if len(ids) == 1:
            if self._copy_version:
                self._wheres.append(
                    f"(toString({node.alias}.snowflake_id) = toString({ids[0]}) "
                    f"OR toString({node.alias}.source_id) = toString({ids[0]}))"
                )
            else:
                self._wheres.append(f"{node.alias}.snowflake_id = {ids[0]}")
        else:
            id_list = ", ".join(str(i) for i in ids)
            if self._copy_version:
                copy_id_list = ", ".join(format_cypher_value(str(i)) for i in ids)
                self._wheres.append(
                    f"(toString({node.alias}.snowflake_id) IN [{copy_id_list}] "
                    f"OR toString({node.alias}.source_id) IN [{copy_id_list}])"
                )
            else:
                self._wheres.append(f"{node.alias}.snowflake_id IN [{id_list}]")
        return ""

    def visit_match_edge_by_prop_node(self, node) -> str:
        """MATCH ()-[e1]->() WHERE e1.confidence > 0.8"""
        self._matches.append(f"MATCH ()-[{node.alias}]->()")
        self._scope_alias(node.alias)
        for cond in node.conditions:
            self._wheres.append(self._render_condition(cond, node.alias))
        return ""

    def visit_create_node(self, node) -> str:
        """CREATE (n1:Person {name: 'Alice', age: 30})"""
        prop_items = []
        props = dict(node.props)
        if self._copy_version:
            props["copy_version"] = self._copy_version
        for k, v in props.items():
            param = self._next_param(v)
            prop_items.append(f"{k}: {param}")
        if prop_items:
            props_str = " {" + ", ".join(prop_items) + "}"
        else:
            props_str = ""
        self._with_clauses.append(f"CREATE ({node.alias}:{node.label}{props_str})")
        self._returns.append(f"RETURN {node.alias}")
        return ""

    def visit_filter_node(self, node) -> str:
        """追加 WHERE 条件（与已有条件 AND 合并）"""
        for cond in node.conditions:
            self._wheres.append(self._render_condition(cond, node.alias))
        return ""

    def visit_not_node(self, node) -> str:
        """追加 NOT (...) 条件"""
        sub_conditions = []
        for cond in node.conditions:
            sub_conditions.append(self._render_condition(cond, node.alias))
        if len(sub_conditions) == 1:
            self._wheres.append(f"NOT ({sub_conditions[0]})")
        else:
            self._wheres.append(f"NOT ({' AND '.join(sub_conditions)})")
        return ""

    def visit_traverse_node(self, node) -> str:
        """(n1)-[:WORKS_AT]->(n2) 或 (n1)<-[:WORKS_AT]-(n2) — 追加到 MATCH 行"""
        # 通配 * → 空关系括号 []
        type_str = "" if node.rel_type == "*" else f":{node.rel_type}"

        # 关系属性
        if node.rel_props:
            items = [f"{k}: {format_cypher_value(v)}" for k, v in node.rel_props.items()]
            rel_part = f"[{type_str} {{{', '.join(items)}}}]"
        else:
            rel_part = f"[{type_str}]"

        # 追加到最后一个 MATCH 行（in=上游入边 → 反向箭头）
        if self._matches:
            if node.direction == "in":
                self._matches[-1] += f"<-{rel_part}-({node.target_alias})"
            else:
                self._matches[-1] += f"-{rel_part}->({node.target_alias})"
        self._scope_alias(node.target_alias)

        return ""

    def visit_traverse_rel_node(self, node) -> str:
        """(n1)-[r1:WORKS_AT]->() 或 (n1)<-[r1:WORKS_AT]-() — 获取关系对象"""
        rel_part = f"[{node.rel_alias}:{node.rel_type}]"
        if self._matches:
            if node.direction == "in":
                self._matches[-1] += f"<-{rel_part}-(n_next_{node.rel_alias})"
            else:
                self._matches[-1] += f"-{rel_part}->(n_next_{node.rel_alias})"
        self._scope_alias(node.rel_alias)
        self._scope_alias(f"n_next_{node.rel_alias}")
        return ""

    def visit_set_prop_node(self, node) -> str:
        """SET n1.name = $p0"""
        param = self._next_param(node.value)
        self._with_clauses.append(f"SET {node.alias}.{node.prop} = {param}")
        self._returns.append(f"RETURN {node.alias}")
        return ""

    def visit_list_op_node(self, node) -> str:
        """列表属性操作"""
        ref = f"{node.alias}.{node.prop}"

        if node.op == "list_append":
            values = node.values
            param = self._next_param(values)
            self._with_clauses.append(f"SET {ref} = {ref} + {param}")
        elif node.op == "list_remove":
            vals = node.values
            if len(vals) == 1:
                self._with_clauses.append(
                    f"SET {ref} = [x IN {ref} WHERE x <> {format_cypher_value(vals[0])}]"
                )
            else:
                val_literals = [format_cypher_value(v) for v in vals]
                val_list = ", ".join(val_literals)
                self._with_clauses.append(
                    f"SET {ref} = [x IN {ref} WHERE NOT x IN [{val_list}]]"
                )
        elif node.op == "list_clear":
            self._with_clauses.append(f"SET {ref} = []")

        self._returns.append(f"RETURN {node.alias}")
        return ""

    def visit_delete_node(self, node) -> str:
        """DETACH DELETE n1 或 DELETE n1"""
        if node.detach:
            self._with_clauses.append(f"DETACH DELETE {node.alias}")
        else:
            self._with_clauses.append(f"DELETE {node.alias}")
        return ""

    def visit_empty_node(self, node) -> str:
        """SET n1 = {} — 清空所有属性"""
        self._with_clauses.append(f"SET {node.alias} = {{}}")
        self._returns.append(f"RETURN {node.alias}")
        return ""

    def visit_remove_rel_node(self, node) -> str:
        """DELETE r1 — 断开关系"""
        self._with_clauses.append(f"DELETE {node.alias}")
        return ""

    def visit_return_node(self, node) -> str:
        """RETURN n1.name, n1.age"""
        if not node.projections or node.projections == ["*"]:
            self._returns.append(f"RETURN {node.alias}")
        else:
            projections = [self._property_ref(node.alias, p) for p in node.projections]
            self._returns.append(f"RETURN {', '.join(projections)}")
        return ""

    def visit_limit_node(self, node) -> str:
        """LIMIT 10"""
        self._limit = f"LIMIT {node.n}"
        return ""

    def visit_order_by_node(self, node) -> str:
        """ORDER BY n1.name DESC"""
        # 如果 expr 已含 . 或空格前缀，不重复加 alias
        parts = node.expr.split()
        if parts:
            prop = parts[0].split(".", 1)[-1]
            suffix = " " + " ".join(parts[1:]) if len(parts) > 1 else ""
            self._order_by = f"ORDER BY {self._property_ref(node.alias, prop)}{suffix}"
        return ""

    def visit_agg_node(self, node) -> str:
        """count(n1) / sum(n1.salary) etc."""
        if node.prop:
            expr = f"{node.func}({self._property_ref(node.alias, node.prop)})"
        else:
            expr = f"{node.func}({node.alias})"
        self._returns.append(f"RETURN {expr}")
        return ""

    def visit_collect_node(self, node) -> str:
        """collect(n1.name)"""
        self._returns.append(f"RETURN collect({self._property_ref(node.alias, node.prop)})")
        return ""

    def visit_unwind_node(self, node) -> str:
        """UNWIND n1.skills AS skill"""
        self._returns.append(f"UNWIND {self._property_ref(node.alias, node.prop)} AS {node.prop}")
        return ""

    def visit_distinct_node(self, node) -> str:
        """RETURN DISTINCT n1.department"""
        self._returns.append(f"RETURN DISTINCT {self._property_ref(node.alias, node.prop)}")
        return ""
