"""
AST 优化器 (Optimizer)
======================
在编译前对 AST 进行语义保持的等价变换。

约束:
- 输入和输出必须是 ASTNode 对象
- 禁止直接生成 Cypher 字符串
"""

from __future__ import annotations

from .nodes import (
    ASTNode,
    FilterNode,
    NotNode,
)


class ASTOptimizer:
    """AST 优化器 — 合并相邻同类节点，消除无效操作。"""

    def optimize(self, nodes: list[ASTNode]) -> list[ASTNode]:
        """对 AST 节点列表执行优化 pass，返回新列表。"""
        if not nodes:
            return nodes

        nodes = self._merge_adjacent_filters(nodes)
        nodes = self._remove_empty_nodes(nodes)
        return nodes

    def _merge_adjacent_filters(self, nodes: list[ASTNode]) -> list[ASTNode]:
        """合并连续的 FilterNode / NotNode。

        .filter('[age>18]').filter('[active=true]') → 合并为一个 FilterNode
        .not('[level="I"]').not('[status="X"]')     → 合并为一个 NotNode
        """
        if len(nodes) <= 1:
            return nodes

        merged: list[ASTNode] = []
        i = 0
        while i < len(nodes):
            current = nodes[i]

            if isinstance(current, FilterNode):
                # 连续收集相邻 FilterNode
                all_conds = list(current.conditions)
                j = i + 1
                while j < len(nodes) and isinstance(nodes[j], FilterNode):
                    all_conds.extend(nodes[j].conditions)
                    j += 1
                if j > i + 1:
                    merged.append(FilterNode(alias=current.alias, conditions=all_conds))
                    i = j
                else:
                    merged.append(current)
                    i += 1

            elif isinstance(current, NotNode):
                # 连续收集相邻 NotNode
                all_conds = list(current.conditions)
                j = i + 1
                while j < len(nodes) and isinstance(nodes[j], NotNode):
                    all_conds.extend(nodes[j].conditions)
                    j += 1
                if j > i + 1:
                    merged.append(NotNode(alias=current.alias, conditions=all_conds))
                    i = j
                else:
                    merged.append(current)
                    i += 1

            else:
                merged.append(current)
                i += 1

        return merged

    def _remove_empty_nodes(self, nodes: list[ASTNode]) -> list[ASTNode]:
        """移除无效节点: 空条件的 FilterNode / NotNode。"""
        return [
            n
            for n in nodes
            if not (
                (isinstance(n, FilterNode) and not n.conditions)
                or (isinstance(n, NotNode) and not n.conditions)
            )
        ]
