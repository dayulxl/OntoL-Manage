"""DB 操作规范 — 告诉 LLM 各种 Memgraph 操作的正确写法。"""
from business.prompts.common.db.memgraph_ops import MEMGRAPH_OPS_SPEC, MEMGRAPH_OPS_BRIEF

__all__ = ["MEMGRAPH_OPS_SPEC", "MEMGRAPH_OPS_BRIEF"]
