"""
管道步骤定义 — 前端初始化的 SSOT。
"""

# 5 步推理管道标签（key → 中文标签）
PIPELINE_STEP_LABELS = {
    "intent_parse": "意图解析",
    "knowledge_search": "知识检索",
    "reasoning": "推理校验",
    "graph_traverse": "图遍历",
    "self_check": "自校验",
}

# 工具 → 步骤映射
TOOL_TO_STEP: dict[str, str] = {}


def step_label_kv() -> list[dict]:
    """返回 {key, label} 数组供前端使用。"""
    return [{"key": k, "label": v} for k, v in PIPELINE_STEP_LABELS.items()]
