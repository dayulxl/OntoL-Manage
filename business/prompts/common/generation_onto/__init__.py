"""本体生成提示词 — 节点/关系/装配/修改/合体 统一出口。"""
from .generation_onto import ONTOLOGY_GENERATION_SPEC
from .generation_relation import ONTOLOGY_RELATION_SPEC
from .generation_Integration import ONTOLOGY_INTEGRATION_SPEC
from .generation_modify import ONTOLOGY_MODIFY_SPEC
from .generation import ONTOLOGY_GENERATION_FULL

__all__ = [
    "ONTOLOGY_GENERATION_SPEC",
    "ONTOLOGY_RELATION_SPEC",
    "ONTOLOGY_INTEGRATION_SPEC",
    "ONTOLOGY_MODIFY_SPEC",
    "ONTOLOGY_GENERATION_FULL",
]
