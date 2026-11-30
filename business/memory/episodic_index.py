"""
对话/情景记忆索引服务
=====================
将对话摘要写入 ChromaDB + SQLite，支持跨会话模糊回忆。

Collection: ontol_episodic_memory
索引字段: 对话摘要 + 事件描述 → session_id / user_id

存储: ChromaDB (向量检索) + ontol_episodic_memories (二维表详情)
检索: 先 ChromaDB 模糊搜索 → 拿 id 去 SQLite 查完整记录

用法:
    from business.memory.episodic_index import remember, recall

    # 记忆一个对话摘要
    remember(user_id="U001", session_id="chat-xxx", summary="讨论了电力系统数据模型设计")

    # 跨会话模糊回忆
    results = recall("我们上次讨论了什么电力相关的东西？", user_id="U001")
    # → [{session_id, summary, similarity, created_at}]
"""
from __future__ import annotations

import json
from typing import Any

from business.tool.dateUtils import DateUtils
from business.tool.uuid_gen import new_id
from common.utils.logger import get_logger
from infrastructure.chromadb import get_collection
from infrastructure.db.db_driver import get_driver

logger = get_logger(__name__)

_COLLECTION_NAME = "ontol_episodic_memory"


def _col():
    """获取情景记忆 Collection。"""
    return get_collection(_COLLECTION_NAME)


# ═══════════════════════════════════════════════════════════════
# 写入 — 同时写 ChromaDB + SQLite
# ═══════════════════════════════════════════════════════════════

def remember(
    summary: str,
    *,
    userId: str = "",
    sessionId: str = "",
    eventMetadata: dict | None = None,
    facts: dict[str, str] | None = None,
) -> str:
    """写入一条情景记忆（AI 对话结束后自动调用）。

    同时写入 ChromaDB（向量索引）+ ontol_episodic_memories（二维表详情）。

    Args:
        summary: 对话摘要（如 "讨论了电力系统数据模型设计，创建了5个本体节点"）
        userId: 用户 ID
        sessionId: 会话 ID（聊天对话 chat_id / 任务执行 task_flow_id）
        eventMetadata: 附加 JSON（如 tokens_used / model / tools_called）
        facts: 对话期间提取的长期事实 {key: value}，写入 ontol_long_term_facts

    Returns:
        记忆记录 ID
    """
    rid = new_id()
    now = DateUtils.now()

    # ── 1. ChromaDB 向量索引 ──
    # 将 facts 拼入 document 增加召回精度
    doc = summary
    if facts:
        factsParts = [f"{k}: {v}" for k, v in facts.items()]
        doc = summary + " | " + " | ".join(factsParts)

    meta = {
        "id": rid,
        "user_id": userId,
        "session_id": sessionId,
        "summary": summary,
        "event_metadata": json.dumps(eventMetadata or {}, ensure_ascii=False),
        "created_at": now,
    }
    try:
        _col().add(documents=[doc], metadatas=[meta], ids=[rid])
    except Exception as e:
        logger.warning("ChromaDB episodic add failed", extra={"error": str(e)})

    # ── 2. SQLite 持久化 ──
    driver = get_driver()
    driver.execute_sync(
        """INSERT INTO ontol_episodic_memories
           (id, user_id, session_id, summary, event_metadata, create_time, create_user)
           VALUES (?,?,?,?,?,?,?)""",
        (rid, userId, sessionId, summary,
         json.dumps(eventMetadata or {}, ensure_ascii=False),
         now, userId),
    )

    # ── 3. 长期事实写入 ──
    if facts:
        for key, value in facts.items():
            factId = new_id()
            try:
                driver.execute_sync(
                    """INSERT OR REPLACE INTO ontol_long_term_facts
                       (id, user_id, fact_key, fact_value, confidence, create_time, create_user)
                       VALUES (?,?,?,?,0.95,?,?)""",
                    (factId, userId, key, str(value), now, userId),
                )
            except Exception:
                pass

    return rid


# ═══════════════════════════════════════════════════════════════
# 召回 — ChromaDB 模糊搜索 → SQLite 详情
# ═══════════════════════════════════════════════════════════════

def recall(keyword: str, *, userId: str = "", nResults: int = 10) -> list[dict]:
    """跨会话模糊回忆。

    先 ChromaDB 向量检索 → 拿记忆 ID 去 SQLite 查完整记录。

    Args:
        keyword: 模糊搜索词（如 "我们上周讨论了什么电力相关"）
        userId: 用户 ID（限定范围），空=全局搜索
        nResults: 返回数量

    Returns:
        [{id, session_id, user_id, summary, event_metadata, similarity, created_at}]
    """
    # ── 1. ChromaDB 向量检索 ──
    try:
        where = {"user_id": userId} if userId else None
        result = _col().query(query_texts=[keyword], n_results=nResults, where=where)
    except Exception as e:
        logger.error("ChromaDB episodic recall failed", extra={"keyword": keyword, "error": str(e)})
        return []

    if not result or not result.get("ids") or not result["ids"][0]:
        return []

    ids0 = result["ids"][0]
    metas0 = result.get("metadatas", [[]])[0] or []
    dists0 = result.get("distances", [[]])[0] or []

    # ── 2. SQLite 补全详情 ──
    items: list[dict] = []
    for i, cid in enumerate(ids0):
        item: dict = {"id": cid}
        if i < len(metas0) and metas0[i]:
            item.update(metas0[i])
        if i < len(dists0):
            item["distance"] = round(dists0[i], 4)
            item["similarity"] = round(max(0, 1 - dists0[i]), 4)
        items.append(item)

    return items


def recallFromSQLite(keyword: str = "", *, userId: str = "", limit: int = 20) -> list[dict]:
    """从 SQLite 直接查近期情景记忆（降级 / 精确查询用）。"""
    driver = get_driver()
    where = "WHERE delete_flag='0'"
    params: list = []
    if userId:
        where += " AND user_id=?"
        params.append(userId)
    if keyword:
        where += " AND summary LIKE ?"
        params.append(f"%{keyword}%")

    rows = driver.fetchall_sync(
        f"SELECT * FROM ontol_episodic_memories {where} ORDER BY create_time DESC LIMIT ?",
        (*params, limit),
    )
    return list(rows) if rows else []


# ═══════════════════════════════════════════════════════════════
# 维护
# ═══════════════════════════════════════════════════════════════

def deleteMemory(memoryId: str) -> bool:
    """软删除一条情景记忆（ChromaDB + SQLite 双删）。"""
    # ChromaDB 物理删除
    try:
        _col().delete(ids=[memoryId])
    except Exception:
        pass
    # SQLite 软删除
    driver = get_driver()
    rows = driver.execute_sync(
        "UPDATE ontol_episodic_memories SET delete_flag='1', update_time=? WHERE id=?",
        (DateUtils.now(), memoryId),
    )
    return rows > 0
