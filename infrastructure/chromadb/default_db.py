"""
ChromaDB 默认 Collection — 系统启动时自动初始化
============================================
对标 ontol.db 的 SQLite 种子建表逻辑。

默认 Collection：
    ontol_default                  — 通用向量存储（向后兼容）
    ontol_ontology_knowledge      — 本体知识库（本体名称/同义词/错意词 → snowflake_id）
    ontol_episodic_memory         — 对话/情景记忆库（历史对话摘要/模糊交互事件）

检索架构：
    模糊提问 → ① ChromaDB 向量检索 (ontology_knowledge) → ② 拿到 snowflake_id
              → ③ Memgraph 图推理 (execute_cypher / traverse) → ④ 返回结果
    跨会话回忆 → ① ChromaDB (episodic_memory) → ② 召回历史事件摘要
                → ③ SQLite 查 ontol_char / ontol_episodic_memories 详情
"""
from infrastructure.chromadb.chroma_client import get_client

_DEFAULT_COLLECTIONS = [
    {
        "name": "ontol_ontology_knowledge",
        "description": (
            "本体知识库 — 存储本体的 name/同义词/错意词 及其 snowflake_id。"
            "Agent 模糊提问时优先在此检索，找到 snowflake_id 后去 Memgraph 图推理。"
            "通用 Collection，将来可根据项目切换 IP 地址。"
        ),
    },
    {
        "name": "ontol_episodic_memory",
        "description": (
            "对话/情景记忆库 — 存储历史对话摘要和模糊交互事件。"
            "用户跨会话模糊提问时（如'我们上周讨论了什么'），在此语义搜索召回相关历史。"
            "通用 Collection，将来可根据项目切换 IP 地址。"
        ),
    },
]


def init_default_collections() -> None:
    """系统启动时调用 — 确保默认 Collection 存在。"""
    client = get_client()
    for col_def in _DEFAULT_COLLECTIONS:
        name = col_def["name"]
        try:
            client.get_or_create_collection(name)
        except Exception:
            pass
