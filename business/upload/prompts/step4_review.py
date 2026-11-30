"""Step 4 — 最终审查提示词"""


def build_review_prompt(
    original_text: str,
    entities: list[dict],
    relationships: list[dict],
) -> str:
    """[Step 4] 最终审查 — 检查遗漏/分类错误/属性准确性。"""
    entity_summary = []
    for e in entities:
        nm = e.get("name", "?")
        ot = e.get("ont_type", "?")
        props = e.get("properties", {})
        keys = list(props.keys())[:8] if props else []
        entity_summary.append(f"- {nm} (ont_type={ot}, fields={keys})")
    ent_list = "\n".join(entity_summary) if entity_summary else "(无)"

    rel_summary = []
    for r in relationships:
        s = r.get("start_node_id", "?")
        t = r.get("type", "?")
        o = r.get("end_node_id", "?")
        rel_summary.append(f"- {s} -> {t} -> {o}")
    rel_list = "\n".join(rel_summary) if rel_summary else "(无)"

    return f"""你是一个本体建模审查专家。请对照原文审查已抽取的本体模型。

# 原始文本（前 4000 字符）

{original_text[:4000]}

# 已识别实体（{len(entities)} 个）

{ent_list}

# 已拼接关系（{len(relationships)} 条）

{rel_list}

# 审查清单

1. **遗漏检查**: 原文中是否还有实体/关系未被抽取？
2. **分类检查**: 实体的 ont_type 是否正确？
3. **级联链完整性**: 每个 M_ENTITY 的链是否完整？缺少哪个环节？
4. **跨实体共用检查**: 是否有同 M_BEHAVIOR/M_RULE/M_QUALITY 被多个实体共用？（禁止）
5. **action 标记检查**: 每个实体/关系是否标注了 action？

# 输出格式（严格 JSON，只输出此 JSON）

```json
{{
  "review_status": "PASS",
  "issues": [
    {{"severity": "warning", "target": "实体名或关系", "message": "发现的问题"}}
  ],
  "missing_entities": [
    {{"name": "遗漏的实体", "ont_type": "M_ENTITY", "action": "new", "properties": {{}}}}
  ],
  "missing_relationships": [
    {{"type": "R_CONTAINS", "start_node_id": "A", "end_node_id": "B", "action": "new", "properties": {{"ontoL_description": "理由"}}}}
  ],
  "suggestions": ["优化建议"]
}}
```

review_status: PASS=通过 / FAIL=严重问题
只输出 JSON。
"""
