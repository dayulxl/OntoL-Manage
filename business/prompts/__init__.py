"""业务层 — 跨域共享提示词模板。

目录结构:
    common/   — 通用提示词片段（跨域共享，不绑定业务场景）
                 cascade.py — 本体级联顺序
                 prefixes.py — 9种编码前缀 + 边属性规范
                 nodes.py — 节点关键属性 (ontoL_precondition/ontoL_cost/静态属性/ontoL_execution)
    custom/   — 定制提示词片段（特定领域/场景专属，覆盖或增强通用片段）

使用方式:
    # 按需导入
    from business.prompts import ONTOLOGY_CASCADE_SPEC, ONTOLOGY_CASCADE_BRIEF
    from business.prompts import ONTOLOGY_PREFIXES, ONTOLOGY_PREFIXES_SHORT
    from business.prompts import NODE_KEY_PROPS

    # 或直接拿全部
    from business.prompts.common import *
"""

from business.prompts.common import (
    ONTOLOGY_CASCADE_SPEC, ONTOLOGY_CASCADE_BRIEF,
    ONTOLOGY_EDGE_VALIDATION,
    ONTOLOGY_PREFIXES, ONTOLOGY_PREFIXES_SHORT,
    NODE_KEY_PROPS,
    ONTOLOGY_GENERATION_SPEC,
    ONTOLOGY_RELATION_SPEC,
    ONTOLOGY_INTEGRATION_SPEC,
    ONTOLOGY_GENERATION_FULL,
    ONTOLOGY_DSL_SPEC,
    ONTOLOGY_MODIFY_SPEC,
    MEMGRAPH_OPS_SPEC, MEMGRAPH_OPS_BRIEF,
)

__all__ = [
    "ONTOLOGY_CASCADE_SPEC", "ONTOLOGY_CASCADE_BRIEF",
    "ONTOLOGY_EDGE_VALIDATION",
    "ONTOLOGY_PREFIXES", "ONTOLOGY_PREFIXES_SHORT",
    "NODE_KEY_PROPS",
    "ONTOLOGY_GENERATION_SPEC",
    "ONTOLOGY_RELATION_SPEC",
    "ONTOLOGY_INTEGRATION_SPEC",
    "ONTOLOGY_GENERATION_FULL",
    "ONTOLOGY_DSL_SPEC",
    "ONTOLOGY_MODIFY_SPEC",
    "MEMGRAPH_OPS_SPEC", "MEMGRAPH_OPS_BRIEF",
]
