"""Step 2 — 图谱构建提示词（LLM 调用）"""

from business.prompts.common.generation_onto import ONTOLOGY_GENERATION_SPEC
from business.prompts.common.generation_onto import ONTOLOGY_RELATION_SPEC, ONTOLOGY_INTEGRATION_SPEC
from business.prompts.common.dsl import ONTOLOGY_DSL_SPEC


def build_graph_construction_prompt() -> str:
    """[Step 2] 图谱构建核心逻辑 — 业务流转链条拼接。"""
    return r"""# Graph Construction Logic (图谱构建核心逻辑)

将 Step 1 识别的实体按级联链组装成知识网络。

## 核心流转链条
```
M_ENTITY → R_CONTAINS → M_SCENE → R_CONTAINS → M_ACTOR
    → R_VERIFIED_BY → M_QUALITY → R_GOVERNS → M_RULE
    → R_TRIGGERS → M_BEHAVIOR → R_PRODUCES → M_ENTITY（闭环）
```

## 异常处理
M_EXCEPTION 不参与主链，通过 R_RAISES 挂载到 M_RULE/M_BEHAVIOR/M_QUALITY 旁路。文档未提及则跳过。

## 输出格式（严格 JSON）
```json
{
  "relationships": [
    {"type": "R_GOVERNS", "start_node_id": "质量约束", "end_node_id": "规则校验", "action": "new",
     "properties": {"ontoL_condition": "DSL条件", "ruleId": "规则编号", "ontoL_description": "说明"}},
    {"type": "R_TRIGGERS", "start_node_id": "规则校验", "end_node_id": "行为", "action": "new",
     "properties": {"ontoL_condition": "$n([ruleId=xxx]).attr(ontoL_execution_val)=true", "ontoL_description": "说明"}}
  ]
}
```

## Rules
1. 关系 type 从 10 种 R_* 选，start_node_id/end_node_id 必须是已识别实体名称
2. 严格按级联链顺序拼接，每对实体只选最有代表性的关系类型
3. 只输出 JSON

""" + ONTOLOGY_GENERATION_SPEC + ONTOLOGY_RELATION_SPEC + ONTOLOGY_INTEGRATION_SPEC + ONTOLOGY_DSL_SPEC
