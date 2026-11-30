"""
Cypher 编译器 (Compiler)
========================
调度器：遍历 AST → 传递给 Visitor → 拼接为完整 Cypher 字符串。

约束:
- 只作为调度器，不包含具体的 Cypher 语法细节
- 禁止在 Compiler 中写 WHERE / MATCH 等关键字拼写
"""

from __future__ import annotations

from .context import Context
from ..ast.visitor import CypherVisitor
from ..ast.optimizer import ASTOptimizer


class Compiler:
    """AST → Cypher 编译器。

    compile(ctx) 返回完整 Cypher 字符串。
    内部流程: optimize → visit → assemble
    """

    def compile(self, ctx: Context, copy_version: str = "") -> str:
        """将 Context 中的 AST 编译为完整 Cypher 语句。

        Args:
            ctx: 构建完成的 Context（含 AST 节点）

        Returns:
            Cypher 查询字符串
        """
        if not ctx.has_ast():
            return ""

        ast_nodes = list(ctx.ast_nodes)

        # 1. 优化
        optimizer = ASTOptimizer()
        optimized = optimizer.optimize(ast_nodes)

        # 2. Visitor 生成 Cypher
        visitor = CypherVisitor(copy_version=copy_version)
        cypher = visitor.visit(optimized)

        return cypher

    def compile_with_params(self, ctx: Context, copy_version: str = "") -> tuple[str, dict]:
        """Compile a query together with the parameters required to execute it."""
        if not ctx.has_ast():
            return "", {}

        optimized = ASTOptimizer().optimize(list(ctx.ast_nodes))
        visitor = CypherVisitor(copy_version=copy_version)
        return visitor.visit(optimized), visitor.params
