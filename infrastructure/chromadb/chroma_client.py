"""
ChromaDB 客户端 — 持久化向量存储
=============================
对标 infrastructure/graph/neo4j.py 模式。
ChromaDB 是嵌入式向量数据库（Python 原生，无独立服务器），
客户端即数据库连接，无需连接池或异步驱动。

用法:
    from infrastructure.chromadb.chroma_client import get_client
    client = get_client()
    collection = client.get_or_create_collection("chat_memory")
"""
import os
from pathlib import Path

import chromadb
from chromadb import PersistentClient
from chromadb.config import Settings

from common.utils.logger import get_logger

logger = get_logger(__name__)

# 持久化目录
_PERSIST_DIR = str(Path(__file__).resolve().parent / "data")

# 全局客户端（单例）
_client: PersistentClient | None = None


def get_client() -> PersistentClient:
    """获取 ChromaDB 持久化客户端（单例）。

    首次调用时创建客户端并自动初始化持久化目录。

    Returns:
        PersistentClient: ChromaDB 客户端实例
    """
    global _client
    if _client is None:
        os.makedirs(_PERSIST_DIR, exist_ok=True)
        _client = chromadb.PersistentClient(
            path=_PERSIST_DIR,
            settings=Settings(anonymized_telemetry=False),
        )
        logger.info("ChromaDB client initialized", extra={"persist_dir": _PERSIST_DIR})
    return _client


def get_collection(name: str) -> chromadb.Collection:
    """获取或创建指定名称的 Collection。

    Args:
        name: Collection 名称（如 "chat_memory", "knowledge_base"）

    Returns:
        chromadb.Collection
    """
    return get_client().get_or_create_collection(name)


def list_collections() -> list[str]:
    """列出所有 Collection 名称。"""
    return get_client().list_collections()
