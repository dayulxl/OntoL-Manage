"""图节点/边导入状态规范 — LLM 了解导入管线的图查重状态

三种状态由 step1_classify 查 Memgraph 后标记，LLM 看到 _graph_status 知道该怎么处理。

使用方式:
    from business.prompts.common.llm_graph import GRAPH_STATUS_SPEC
    system_prompt += GRAPH_STATUS_SPEC
"""

GRAPH_STATUS_SPEC = """## 图导入状态常量

自动导入管线中，每个实体/关系经 Memgraph 查重后标记 `_graph_status`：

| 状态 | 常量 | 含义 | LLM 处理规则 |
|------|------|------|-------------|
| `"new"` | `GRAPH_STATUS_NEW` | 图中无此节点/边 | 按字段模板全量填写，action="new" |
| `"existing"` | `GRAPH_STATUS_EXISTING` | 图中有且 ont_type 一致 | 已有属性原样保留，只补空字段，action="modified" |
| `"conflict"` | `GRAPH_STATUS_CONFLICT` | 图中有但 ont_type 不一致 | **立即写入 ontol_audit_log**，不参与后续步骤 |

判定逻辑：
```
if (图中无此 name)         → _graph_status = "new"
elif (ont_type 一致)        → _graph_status = "existing"
else (ont_type 不一致)      → _graph_status = "conflict" → 写 audit_log 阻断
```
"""
