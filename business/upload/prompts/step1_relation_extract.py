"""Step 1b — 关系提取提示词（第二次 LLM 调用）"""

from .common import RELATION_ONTOLOGY_TYPES, fmt_ontology_types
from business.prompts.common.generation_onto import ONTOLOGY_RELATION_SPEC
from business.prompts.common.dsl import ONTOLOGY_DSL_SPEC


def build_relation_extract_prompt() -> str:
    """[Step 1b] 关系提取 — Relation Ontology。"""
    r_types_text = fmt_ontology_types(RELATION_ONTOLOGY_TYPES)
    r_codes = ", ".join(t["code"] for t in RELATION_ONTOLOGY_TYPES)

    return f"""# Relation Ontology Definitions (关系本体定义)

{r_types_text}

## Extraction Logic
- **识别主语与宾语**：句子中动作的发起者和接受者
- **匹配谓语动词**：动词映射到关系类型（"调用"→R_CALLS，"导致"→R_TRIGGERS）
- **构建三元组**：(主体, 关系类型, 客体)

## Output Format
```json
{{
  "relationships": [
    {{"type": "R_GOVERNS", "start_node_id": "余额校验规则", "end_node_id": "调用银行接口",
     "action": "new",
     "properties": {{"ontoL_description": "余额校验约束银行接口调用"}}}},
    {{"type": "R_TRIGGERS", "start_node_id": "用户", "end_node_id": "提现请求",
     "action": "new",
     "properties": {{"ontoL_description": "用户触发提现请求"}}}}
  ]
}}
```

## Rules
1. 关系 type 从上方列表选，可选: {r_codes}
2. start_node_id / end_node_id 必须是已识别实体名称
3. 边的 properties 按需填 ontoL_condition、ontoL_execution、ruleId 等
4. 只输出 JSON

""" + ONTOLOGY_RELATION_SPEC + ONTOLOGY_DSL_SPEC
