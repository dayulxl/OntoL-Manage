"""
上下文对象 (Context)
====================
存储单次图查询构建过程中的全部状态。

约束:
- 不可变（@dataclass frozen=True）
- 所有变更通过 fork() 风格的方法返回新实例
- 禁止提供 set_xxx 等修改器方法
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from ..ast.nodes import ASTNode


@dataclass(frozen=True)
class Context:
    """不可变查询构建上下文。

    存储从链式调用开始到 .execute() 前的所有中间状态。
    每次操作通过 replace() 创建新实例，原实例保持不变。
    """

    alias: str = "n0"                         # 当前焦点节点别名
    alias_idx: int = 0                        # 别名自增计数器
    ast_nodes: tuple = ()                     # AST 节点序列（不可变）
    params: dict[str, Any] = field(default_factory=dict)  # 参数化值: {"p0": val, ...}
    param_idx: int = 0                        # 参数名自增计数器
    _has_return: bool = False                 # 是否已生成 RETURN/聚合/写入

    # ── 工厂方法 ────────────────────────────────────────────

    def fork(self) -> "Context":
        """创建当前 Context 的浅拷贝（不可变，仅别名复制）。"""
        return replace(self)

    def with_alias(self, alias: str) -> "Context":
        """设置当前焦点别名。"""
        return replace(self, alias=alias)

    def with_next_alias(self) -> "Context":
        """别名计数器 +1，返回新别名和更新后的 Context。"""
        new_idx = self.alias_idx + 1
        new_alias = f"n{new_idx}"
        return replace(self, alias=new_alias, alias_idx=new_idx)

    def with_next_edge_alias(self) -> "Context":
        """别名计数器 +1，返回新边别名 e{idx} 和更新后的 Context。"""
        new_idx = self.alias_idx + 1
        new_alias = f"e{new_idx}"
        return replace(self, alias=new_alias, alias_idx=new_idx)

    def append_ast_node(self, node: ASTNode) -> "Context":
        """追加 AST 节点（不可变 — 返回新 Context）。"""
        return replace(self, ast_nodes=self.ast_nodes + (node,))

    def add_param(self, value: Any) -> "Context":
        """追加参数化值，返回新 Context。"""
        name = f"p{self.param_idx}"
        new_params = {**self.params, name: value}
        return replace(self, params=new_params, param_idx=self.param_idx + 1)

    def mark_return(self) -> "Context":
        """标记已生成 RETURN 子句。"""
        return replace(self, _has_return=True)

    def has_ast(self) -> bool:
        """是否有 AST 节点。"""
        return len(self.ast_nodes) > 0
