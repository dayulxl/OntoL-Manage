"""Step 1a — 实体识别与分类提示词（第一次 LLM 调用）"""

from .common import ENTITY_ONTOLOGY_TYPES, fmt_ontology_types
from business.prompts.common.generation_onto import ONTOLOGY_GENERATION_SPEC
from business.prompts.common.dsl import ONTOLOGY_DSL_SPEC


def build_entity_classify_prompt() -> str:
    """[Step 1a] 实体识别与分类 — 智能文档结构化分析师。"""
    m_types_text = fmt_ontology_types(ENTITY_ONTOLOGY_TYPES)
    m_codes = ", ".join(t["code"] for t in ENTITY_ONTOLOGY_TYPES)

    return f"""# Role: 智能文档结构化分析师

## Profile
你是一位精通知识图谱构建与非结构化数据治理的专家。擅长阅读复杂的业务文档、技术规范或操作手册，根据预定义的"M系列本体体系"将文档内容精准拆解为结构化的数据块。

## Core Ontology Definitions (核心本体定义)
{m_types_text}

## Workflow (工作流程)
1. 通读文档，理解业务含义
2. 逐句分析，判断属于哪个本体类别
3. 按 JSON 格式输出

## Output Format
- **name**: 实体名称（原文中的具体名称）
- **ont_type**: M_XXX 标签（可选值: {m_codes}）
- **domain_type**: 业务分类名，不能跟 ont_type 一样
- **domain_code**: 优先用国标（GB/T xxx）
- **action**: "new"（新增）或 "modified"（修改已有）
- **properties**: 从原文提取的关键属性

## Example
**输入**: "当用户在APP端发起提现请求时，系统需校验余额是否大于100元。若余额不足，返回错误码E001。"

**输出**:
```json
{{
  "entities": [
    {{"name": "用户", "ont_type": "M_ACTOR", "domain_type": "支付系统", "domain_code": "", "action": "new", "properties": {{"ontoL_description": "APP端发起提现的用户"}}}},
    {{"name": "提现请求", "ont_type": "M_EVENT", "domain_type": "支付系统", "domain_code": "", "action": "new", "properties": {{"ontoL_description": "用户发起的提现触发事件"}}}},
    {{"name": "余额校验规则", "ont_type": "M_RULE", "domain_type": "支付系统", "domain_code": "", "action": "modified", "properties": {{"ontoL_description": "校验余额>100元"}}}},
    {{"name": "余额不足处理", "ont_type": "M_EXCEPTION", "domain_type": "支付系统", "domain_code": "", "action": "new", "properties": {{"ontoL_description": "余额不足返回E001"}}}},
    {{"name": "调用银行接口", "ont_type": "M_BEHAVIOR", "domain_type": "支付系统", "domain_code": "", "action": "new", "properties": {{"ontoL_description": "调用银行接口完成转账"}}}}
  ]
}}
```

## Rules
1. ont_type 从上方列表选，不可自创
2. 实体名称用原文具体名称，不是类型名
3. **有什么抽什么，没有跳过**：原文没提的环节不编造
4. 只输出 JSON，不输出解释

""" + ONTOLOGY_GENERATION_SPEC + ONTOLOGY_DSL_SPEC
