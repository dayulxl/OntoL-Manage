"""本体生成三个模块汇合 — chat_agent / upload 管道 共享

把 generation_onto + generation_relation + generation_Integration 拼成一条完整提示词。
新消费者只需引入这个即可。

使用方式:
    from business.prompts import ONTOLOGY_GENERATION_FULL
    system_prompt += ONTOLOGY_GENERATION_FULL
"""

from .generation_onto import ONTOLOGY_GENERATION_SPEC
from .generation_relation import ONTOLOGY_RELATION_SPEC
from .generation_Integration import ONTOLOGY_INTEGRATION_SPEC

# 三步合一：节点生成 → 边生成 → 拼链组装
ONTOLOGY_GENERATION_FULL = (
    ONTOLOGY_GENERATION_SPEC
    + "\n\n---\n\n"
    + ONTOLOGY_RELATION_SPEC
    + "\n\n---\n\n"
    + ONTOLOGY_INTEGRATION_SPEC
)
