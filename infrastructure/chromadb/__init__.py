"""
ChromaDB 向量数据库 — 基础设施层
==============================
embedding 元数据持久化（对话记忆 / 知识检索 / RAG）。

用法:
    from infrastructure.chromadb import get_client, get_collection

    col = get_collection("chat_memory")
    col.add(documents=["..."], metadatas=[{...}], ids=["uuid"])
    results = col.query(query_texts=["..."], n_results=10)
"""
from infrastructure.chromadb.chroma_client import get_client, get_collection, list_collections
