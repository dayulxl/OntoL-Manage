"""
本体知识库索引服务
================
将 Memgraph 图节点的名称/同义词/错意词同步到 ChromaDB，
支持 Agent 模糊提问时先向量检索再图推理。

Collection: ontol_ontology_knowledge
索引字段: name + synonym + queryVariant → snowflake_id

用法:
    from business.ontology.onto_index_service import index_node, search_ontology

    # 索引单个节点
    index_node(snowflake_id, name, ont_type, synonym="", queryVariant="", description="")

    # 全量重建索引（从 Memgraph 拉全量节点写入 ChromaDB）
    rebuild_index()

    # Agent 模糊搜索
    results = search_ontology("那个处理电力数据的东西")  # → [{id, name, snowflake_id, ont_type, ...}]
"""
from __future__ import annotations

from uuid import uuid4

from common.utils.logger import get_logger
from infrastructure.chromadb import get_client, get_collection

logger = get_logger(__name__)

_COLLECTION_NAME = "ontol_ontology_knowledge"


def _col():
    """获取本体知识库 Collection。"""
    return get_collection(_COLLECTION_NAME)


# ═══════════════════════════════════════════════════════════════
# 单节点索引
# ═══════════════════════════════════════════════════════════════

def syncNode(
    snowflake_id: int,
    name: str,
    ont_type: str = "",
    *,
    synonym: str = "",
    queryVariant: str = "",
    description: str = "",
    code: str = "",
) -> None:
    """图节点变更时同步 ChromaDB 索引（新增/更新名称均调用此函数）。

    当往 Memgraph 插入节点时调用 → upsert 新索引。
    当修改节点 name/synonym/queryVariant 时调用 → upsert 覆盖旧索引。
    删节点需额外调 deleteNode(snowflake_id)。

    索引内容:
        - name → 向量化 → 关联 snowflake_id
        - synonym（同义词）→ 向量化 → 关联 snowflake_id
        - queryVariant（错意词）→ 向量化 → 关联 snowflake_id
    """
    indexNode(snowflake_id, name, ont_type, synonym=synonym,
              queryVariant=queryVariant, description=description, code=code)


def indexNode(
    snowflake_id: int,
    name: str,
    ont_type: str = "",
    *,
    synonym: str = "",
    queryVariant: str = "",
    description: str = "",
    code: str = "",
) -> None:
    """索引单个图节点到 ChromaDB。

    Args:
        snowflake_id: 图节点 snowflake_id
        name: 节点名称
        ont_type: 本体类型
        synonym: 同义词（逗号分隔）
        queryVariant: 错意词/变体词（逗号分隔）
        description: 描述
        code: 节点编码
    """
    document = _buildDocument(name, ont_type, synonym, queryVariant, description, code)
    nodeId = str(snowflake_id)

    metadata = {
        "snowflake_id": snowflake_id,
        "name": name,
        "ont_type": ont_type,
        "synonym": synonym,
        "queryVariant": queryVariant,
        "code": code,
    }

    try:
        # upsert 按 id — 同 snowflake_id 覆盖旧记录
        _col().upsert(documents=[document], metadatas=[metadata], ids=[nodeId])
    except Exception as e:
        logger.warning("ChromaDB index node failed", extra={"snowflake_id": snowflake_id, "error": str(e)})


def deleteNode(snowflake_id: int) -> None:
    """从 ChromaDB 删除指定节点的向量索引。"""
    try:
        _col().delete(ids=[str(snowflake_id)])
    except Exception as e:
        logger.warning("ChromaDB delete node failed", extra={"snowflake_id": snowflake_id, "error": str(e)})


# ═══════════════════════════════════════════════════════════════
# 批量索引
# ═══════════════════════════════════════════════════════════════

def indexNodes(nodes: list[dict]) -> int:
    """批量索引图节点。

    Args:
        nodes: [{snowflake_id, name, ont_type, synonym?, queryVariant?, description?, code?}]

    Returns:
        成功索引数
    """
    if not nodes:
        return 0

    docs, metas, ids = _index_payload(nodes)

    try:
        _col().upsert(documents=docs, metadatas=metas, ids=ids)
        return len(ids)
    except Exception as e:
        logger.error("ChromaDB batch index failed", extra={"error": str(e), "count": len(ids)})
        return 0


def _index_payload(nodes: list[dict]) -> tuple[list[str], list[dict], list[str]]:
    docs, metas, ids = [], [], []
    for n in nodes:
        sf = n.get("snowflake_id")
        if sf is None:
            continue
        name = n.get("name") or ""
        docs.append(_buildDocument(
            name,
            n.get("ont_type", ""),
            n.get("synonym", ""),
            n.get("queryVariant", ""),
            n.get("description", ""),
            n.get("code", ""),
        ))
        metas.append({
            "snowflake_id": sf,
            "name": name,
            "ont_type": n.get("ont_type", ""),
            "synonym": n.get("synonym", ""),
            "queryVariant": n.get("queryVariant", ""),
            "code": n.get("code", ""),
        })
        ids.append(str(sf))

    return docs, metas, ids


# ═══════════════════════════════════════════════════════════════
# 全量重建
# ═══════════════════════════════════════════════════════════════

async def rebuildIndex() -> int:
    """从 Memgraph 全量拉取节点重建本体知识库索引。

    先读取图并写入临时 collection，成功后切换正式 collection。

    Returns:
        索引节点数
    """
    from infrastructure.graph.neo4j import get_driver

    driver = await get_driver()
    nodes: list[dict] = []
    last_id = -1
    async with driver.session() as session:
        while True:
            result = await session.run(
                "MATCH (n) "
                "WHERE (n.copy_version IS NULL OR n.copy_version = '') "
                "AND n.snowflake_id IS NOT NULL AND n.snowflake_id > $last_id "
                "RETURN n.snowflake_id AS snowflake_id, n.name AS name, "
                "n.ont_type AS ont_type, n.ontoL_synonym AS synonym, "
                "n.ontoL_query_variant AS queryVariant, n.ontoL_description AS description, "
                "n.code AS code ORDER BY n.snowflake_id LIMIT 500",
                last_id=last_id,
            )
            batch = [dict(rec) for rec in await result.data()]
            if not batch:
                break
            nodes.extend(batch)
            last_id = batch[-1]["snowflake_id"]

    client = get_client()
    old_collection = _col()
    stage_name = f"{_COLLECTION_NAME}_stage_{uuid4().hex}"
    backup_name = f"{_COLLECTION_NAME}_backup_{uuid4().hex}"
    stage = client.create_collection(stage_name)
    old_renamed = False
    stage_promoted = False
    try:
        for offset in range(0, len(nodes), 500):
            batch = nodes[offset:offset + 500]
            docs, metas, ids = _index_payload(batch)
            stage.upsert(documents=docs, metadatas=metas, ids=ids)
        if stage.count() != len(nodes):
            raise RuntimeError("ChromaDB 本体索引写入数量不一致")
        old_collection.modify(name=backup_name)
        old_renamed = True
        stage.modify(name=_COLLECTION_NAME)
        stage_promoted = True
    except Exception:
        if old_renamed and not stage_promoted:
            old_collection.modify(name=_COLLECTION_NAME)
        if not stage_promoted:
            client.delete_collection(stage_name)
        raise
    client.delete_collection(backup_name)

    logger.info("ChromaDB ontology index rebuilt", extra={"count": len(nodes)})
    return len(nodes)


# ═══════════════════════════════════════════════════════════════
# 模糊搜索
# ═══════════════════════════════════════════════════════════════

def searchOntology(keyword: str, *, nResults: int = 10) -> list[dict]:
    """Agent 模糊提问 → 向量检索本体知识库 → 返回匹配的图节点列表。

    搜到后拿到 snowflake_id，再去 Memgraph 做图推理。

    Args:
        keyword: 用户模糊提问的关键词（如 "那个处理电力数据的东西"）
        nResults: 返回数量

    Returns:
        [{id, snowflake_id, name, ont_type, synonym, queryVariant, code, distance}]
        按相似度降序排列
    """
    try:
        result = _col().query(query_texts=[keyword], n_results=nResults)
    except Exception as e:
        logger.error("ChromaDB ontology search failed", extra={"keyword": keyword, "error": str(e)})
        return []

    if not result or not result.get("ids") or not result["ids"][0]:
        return []

    items: list[dict] = []
    ids0 = result["ids"][0]
    metas0 = result.get("metadatas", [[]])[0] or []
    dists0 = result.get("distances", [[]])[0] or []

    for i, cid in enumerate(ids0):
        item: dict = {"id": cid}
        if i < len(metas0) and metas0[i]:
            item.update(metas0[i])
        # distance 越小越相似（cosine）；转为 0~1 的相似度
        if i < len(dists0):
            item["distance"] = round(dists0[i], 4)
            item["similarity"] = round(max(0, 1 - dists0[i]), 4)
        items.append(item)

    return items


# ═══════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════

def _buildDocument(name: str, ont_type: str, synonym: str, queryVariant: str, description: str, code: str) -> str:
    """拼 ChromaDB 文档 — 权重排序：name > synonym > queryVariant > 其他。"""
    parts = [name, name]  # name 重复一次（加权）
    if synonym:
        parts.extend(synonym.split(","))
    if queryVariant:
        parts.extend(queryVariant.split(","))
    if code:
        parts.append(code)
    if description:
        parts.append(description)
    if ont_type:
        parts.append(ont_type)
    return " | ".join(str(p).strip() for p in parts if str(p).strip())
