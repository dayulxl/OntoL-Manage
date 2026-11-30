"""
沙盘推演 — 副本配置 & 初始节点关系 业务服务
------------------------------------------
纯业务编排：组装数据 → 调 repo → 返回结果。
SQL 全部在 infrastructure/db/situation_repo.py。
"""
from business.tool.uuid_gen import new_id

from infrastructure.db.situation_repo import (
    insert_cope_config,
    upsert_cope_relation,
    delete_cope_relation_physical,
    delete_cope_config_physical,
    insert_cope_relation,
    select_cope_relation,
    select_chat_cope_binding,
    insert_chat_cope_binding,
    delete_chat_cope_binding_by_chat,
    list_cope_configs,
    get_cope_config,
)


# ═══════════════════════════════════════════════════════════════════
# 副本配置
# ═══════════════════════════════════════════════════════════════════

def ensure_cope_version(chat_id: str, chat_name: str = "新对话",
                        cope_mode: str = "02",
                        init_note_id: str = "", init_note_name: str = "",
                        target_note_id: str = "", target_note_name: str = "",
                        init_rel_id: str = "", init_rel_name: str = "") -> str:
    """确保对话有副本版本：已有则返回，没有则自动创建并绑定。

    创建时同步写入三张表：
    1. ontol_cope_config — 副本配置（含 cope_mode 推演模式）
    2. ontol_cope_version_relation — 初始节点/目标节点/初始行为
    3. ontol_chat_cope_version_relation — 对话绑定

    Args:
        chat_id: 对话 ID
        chat_name: 对话名称（作为副本默认名称）
        cope_mode: 推演模式 "00"~"04"
        init_note_id: 初始节点 snowflake_id
        init_note_name: 初始节点名称
        target_note_id: 目标节点 snowflake_id
        target_note_name: 目标节点名称
        init_rel_id: 初始边类型（行为）
        init_rel_name: 初始边类型名称
    """
    existing = select_chat_cope_binding(chat_id)
    if existing:
        return existing

    cope_id = new_id()
    insert_cope_config(cope_id, chat_name, cope_mode=cope_mode)

    # 写入初始节点关系（LLM 提供的 初始节点/目标节点/初始行为）
    if init_note_id:
        insert_cope_relation(cope_id, init_note_id, init_note_name,
                            target_note_id=target_note_id, target_note_name=target_note_name,
                            init_rel_id=init_rel_id, init_rel_name=init_rel_name)

    relation_id = new_id()
    insert_chat_cope_binding(relation_id, chat_id, cope_id)
    return cope_id


def ensure_cope_for_reasoning(chat_id: str, chat_name: str = "新对话",
                              cope_mode: str = "02",
                              init_note_id: str = "", init_note_name: str = "",
                              target_note_id: str = "", target_note_name: str = "",
                              init_rel_id: str = "", init_rel_name: str = "") -> str:
    """确保对话副本存在且关系最新：无则创建，有则替换关系（清旧写新）。

    调用时机：每次 call_reasoner 推理前，确保副本的初始节点/目标节点/初始行为与本次推理一致。

    流程：
    1. 查 ontol_chat_cope_version_relation → 已有绑定则直接取 cope_id
    2. 无绑定 → 创建 ontol_cope_config + ontol_chat_cope_version_relation
    3. 有 init_note_id → 清空旧关系 + 写入新关系（replace_cope_relation）

    Args:
        chat_id: 对话 ID
        chat_name: 对话名称（新建副本时的默认名称）
        cope_mode: 推演模式 "00"~"04"
        init_note_id: 初始节点 snowflake_id
        init_note_name: 初始节点名称
        target_note_id: 目标节点 snowflake_id（00/01/03/04 模式）
        target_note_name: 目标节点名称
        init_rel_id: 初始边类型（02 全链路模式）
        init_rel_name: 初始边类型名称

    Returns:
        副本 ID（32位 hex）
    """
    existing = select_chat_cope_binding(chat_id)
    if existing:
        if init_note_id:
            replace_cope_relation(existing, init_note_id, init_note_name,
                                 target_note_id=target_note_id, target_note_name=target_note_name,
                                 init_rel_id=init_rel_id, init_rel_name=init_rel_name)
        return existing

    cope_id = new_id()
    insert_cope_config(cope_id, chat_name, cope_mode=cope_mode)

    if init_note_id:
        insert_cope_relation(cope_id, init_note_id, init_note_name,
                            target_note_id=target_note_id, target_note_name=target_note_name,
                            init_rel_id=init_rel_id, init_rel_name=init_rel_name)

    relation_id = new_id()
    insert_chat_cope_binding(relation_id, chat_id, cope_id)
    return cope_id


def create_new_cope_version(chat_id: str, chat_name: str = "新对话",
                            cope_mode: str = "02",
                            init_note_id: str = "", init_note_name: str = "",
                            target_note_id: str = "", target_note_name: str = "",
                            init_rel_id: str = "", init_rel_name: str = "") -> str:
    """强制创建全新的副本版本：先软删除旧绑定 → 创建新 cope_config → 写入新绑定。

    用于推理机报"副本空间无对应副本"时——旧的副本空间没有该节点，换一个新的重新克隆。

    Returns:
        新创建的副本 ID（32位 hex）
    """
    # 先清理旧的对话绑定（软删除）
    delete_chat_cope_binding_by_chat(chat_id)

    # 创建新的副本配置
    cope_id = new_id()
    insert_cope_config(cope_id, chat_name, cope_mode=cope_mode)

    # 写入初始节点关系
    if init_note_id:
        insert_cope_relation(cope_id, init_note_id, init_note_name,
                            target_note_id=target_note_id, target_note_name=target_note_name,
                            init_rel_id=init_rel_id, init_rel_name=init_rel_name)

    # 写入新的对话-副本绑定
    relation_id = new_id()
    insert_chat_cope_binding(relation_id, chat_id, cope_id)
    return cope_id


# ═══════════════════════════════════════════════════════════════════
# 初始节点关系
# ═══════════════════════════════════════════════════════════════════

def save_cope_relation(ontol_cope_config_id: str, init_note_id: str, init_note_name: str, target_note_id: str = "", target_note_name: str = "", init_rel_id: str = "", init_rel_name: str = "") -> bool:
    """[FEAT] 写入/更新副本的初始节点关系 — 前端编辑弹窗保存用（upsert）。"""
    upsert_cope_relation(ontol_cope_config_id, init_note_id, init_note_name, target_note_id, target_note_name, init_rel_id, init_rel_name)
    return True


def replace_cope_relation(ontol_cope_config_id: str, init_note_id: str, init_note_name: str,
                         target_note_id: str = "", target_note_name: str = "",
                         init_rel_id: str = "", init_rel_name: str = "") -> bool:
    """替换副本的初始节点关系 — 推理引擎用（先物理删除再插入）。

    强校验：ontol_cope_config_id 为空时拒绝执行。
    """
    if not ontol_cope_config_id:
        raise ValueError("副本ID（copy_version）不能为空，无法写入初始节点关系")

    deleted = delete_cope_relation_physical(ontol_cope_config_id)
    insert_cope_relation(ontol_cope_config_id, init_note_id, init_note_name,
                        target_note_id=target_note_id, target_note_name=target_note_name,
                        init_rel_id=init_rel_id, init_rel_name=init_rel_name)
    return True


def create_cope(name: str, cope_version_status: str = "00", description: str = "", confidence: float = 0, cope_mode: str = "02", max_depth: int = 10, precondition: str = "", weight_mode: str = "highest") -> dict:
    """创建副本配置。"""
    from business.tool.uuid_gen import new_id
    cope_id = new_id()
    insert_cope_config(cope_id, name, cope_version_status=cope_version_status,
                       description=description, confidence=confidence,
                       cope_mode=cope_mode, max_depth=max_depth, precondition=precondition,
                       weight_mode=weight_mode)
    return get_cope_config(cope_id)


async def delete_cope(cope_id: str) -> dict:
    """删除副本配置 + 清除该副本所有图数据。先清图再删配置，防止图删失败时配置已丢。"""
    from infrastructure.graph.neo4j import get_driver as _gd
    # ① 先清除图数据库中的副本节点和边
    node_count = 0
    driver = await _gd()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) WHERE n.copy_version=$cv DETACH DELETE n RETURN count(n) AS cnt",
            cv=cope_id,
        )
        record = await result.single()
        node_count = record["cnt"] if record else 0
    # ② 再删除副本配置（SQLite）
    delete_cope_config_physical(cope_id)
    return {"deleted": True, "cope_id": cope_id, "node_count": node_count}


async def delete_cope_nodes(cope_id: str) -> dict:
    """仅清除副本图节点，保留配置。"""
    from infrastructure.graph.neo4j import get_driver as _gd
    driver = await _gd()
    async with driver.session() as session:
        r = await session.run("MATCH (n) WHERE n.copy_version=$cv DETACH DELETE n RETURN count(n) AS cnt", cv=cope_id)
        count = (await r.single())["cnt"]
    return {"deleted": True, "cope_id": cope_id, "node_count": count}


def get_cope_relation(ontol_cope_config_id: str) -> dict | None:
    """[FEAT] 查询副本的初始节点关系。"""
    return select_cope_relation(ontol_cope_config_id)


async def get_cope_graph(cope_id: str) -> dict:
    """查询副本图数据 + 副本配置信息。"""
    from infrastructure.db.db_driver import get_driver as _biz_db
    from infrastructure.graph.neo4j import get_driver as _graph_db
    from business.reasoning.forward_reason.graph_ops import _auto_props
    from fastapi import HTTPException

    biz = _biz_db()
    rows = biz.fetchall_sync(
        "SELECT c.*, r.init_note_id, r.init_note_name, r.target_note_id, r.target_note_name, r.init_rel_id, r.init_rel_name "
        "FROM ontol_situation_cope_config c "
        "LEFT JOIN ontol_situation_cope_version_relation r ON c.id = r.ontol_situation_cope_config_id AND r.delete_flag='0' "
        "WHERE c.id=? AND c.delete_flag='0'", (cope_id,))
    if not rows: raise HTTPException(status_code=404, detail="Cope version not found")
    cope = rows[0]

    driver = await _graph_db()
    async with driver.session() as session:
        nr = await session.run("MATCH (n) WHERE n.copy_version=$cv RETURN n", cv=cope_id)
        nodes = [{"id": r["n"]["snowflake_id"], "labels": list(r["n"].labels), "properties": _auto_props(dict(r["n"]))} async for r in nr]
        er = await session.run("MATCH ()-[e]->() WHERE e.copy_version=$cv RETURN e, startNode(e).snowflake_id AS ssf, endNode(e).snowflake_id AS tsf", cv=cope_id)
        edges = [{"edge_id": r["e"]["snowflake_id"], "type": r["e"].type, "source_id": r["ssf"], "target_id": r["tsf"], "properties": _auto_props(dict(r["e"]))} async for r in er]

    return {
        "id": cope_id,
        "name": cope.get("name", ""),
        "cope_name": cope.get("name", ""),
        "cope_mode": cope.get("cope_mode", "02"),
        "confidence": cope.get("confidence", 0),
        "max_depth": cope.get("max_depth", 10),
        "description": cope.get("description", ""),
        "cope_version_status": cope.get("cope_version_status", "00"),
        "init_note_id": cope.get("init_note_id", ""),
        "init_note_name": cope.get("init_note_name", ""),
        "target_note_id": cope.get("target_note_id", ""),
        "target_note_name": cope.get("target_note_name", ""),
        "init_rel_id": cope.get("init_rel_id", ""),
        "init_rel_name": cope.get("init_rel_name", ""),
        "nodes": nodes,
        "edges": edges,
    }




# ═══════════════════════════════════════════════════════════════════
# 推演对齐 — 副本空间 ↔ 原始图双向同步
# ═══════════════════════════════════════════════════════════════════

# 副本专属字段 — 对齐时不跟随原始节点属性覆盖
_COPE_RESERVED_KEYS = frozenset({
    "copy_version", "source_id", "copy_state",
    "ontoL_copy_state", "ontoL_precondition", "ontoL_precondition_val", "ontoL_precondition_msg",
    "ontoL_condition", "ontoL_condition_val", "ontoL_condition_msg",
    "ontoL_execution", "ontoL_execution_val", "ontoL_execution_msg",
    "ontoL_impacted_by", "ontoL_impact_oneself", "ontoL_ds_node_cnt",
    "ontoL_db_dynamic_source_val", "ontoL_api_dynamic_source_val",
})


async def cope_align(cope_id: str) -> dict:
    """推演对齐主函数 — 根据推演 ID 找到所有推演数据，对齐到原始图。

    节点对齐：
      - 副本节点有 source_id → 从原始节点拉取新增属性，更新到副本节点
      - 副本节点无 source_id → 在原始图中创建对应节点，回写 source_id 到副本节点
    边对齐：
      - 副本边有 source_id → 从原始边拉取新增属性，更新到副本边
      - 副本边无 source_id → 在原始图中创建对应边，回写 source_id 到副本边

    Args:
        cope_id: 推演副本 ID（copy_version）
    Returns:
        {ok, cope_id, nodes_updated, nodes_created, edges_updated, edges_created, details}
    """
    from infrastructure.graph.neo4j import get_driver
    from business.tool.dateUtils import DateUtils

    driver = await get_driver()

    # 1. 查副本空间所有节点
    nodes = await _queryCopeNodes(driver, cope_id)

    # 2. 查副本空间所有边
    edges = await _queryCopeEdges(driver, cope_id)

    # 3. 对齐节点
    node_stats = await _alignCopeNodes(driver, cope_id, nodes, DateUtils)

    # 4. 对齐边
    edge_stats = await _alignCopeEdges(driver, cope_id, edges, DateUtils)

    # 组装结果
    details = []
    if node_stats["updated"] > 0:
        details.append(f"节点属性同步: {node_stats['updated']} 个")
    if node_stats["created"] > 0:
        details.append(f"节点新增到原图: {node_stats['created']} 个")
    if edge_stats["updated"] > 0:
        details.append(f"边属性同步: {edge_stats['updated']} 条")
    if edge_stats["created"] > 0:
        details.append(f"边新增到原图: {edge_stats['created']} 条")

    return {
        "ok": True,
        "cope_id": cope_id,
        "nodes_updated": node_stats["updated"],
        "nodes_created": node_stats["created"],
        "edges_updated": edge_stats["updated"],
        "edges_created": edge_stats["created"],
        "details": details,
    }


# ═══ 查询辅助 ═══

async def _queryCopeNodes(driver, cope_id: str) -> list[dict]:
    """查副本空间所有节点。返回 [{sf, labels, props, source_id}]。"""
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) WHERE n.copy_version = $cv "
            "RETURN n.snowflake_id AS sf, labels(n) AS labels, properties(n) AS props",
            cv=cope_id,
        )
        nodes = []
        async for record in result:
            props = dict(record["props"])
            nodes.append({
                "sf": record["sf"],
                "labels": list(record["labels"]),
                "props": props,
                "source_id": props.get("source_id"),
            })
        return nodes


async def _queryCopeEdges(driver, cope_id: str) -> list[dict]:
    """查副本空间所有边（两端节点均在副本空间内）。全链路 snowflake。"""
    async with driver.session() as session:
        result = await session.run(
            "MATCH (a)-[r]->(b) WHERE a.copy_version = $cv AND b.copy_version = $cv "
            "RETURN r.snowflake_id AS edge_sf, type(r) AS rel_type, properties(r) AS props, "
            "a.snowflake_id AS src_sf, b.snowflake_id AS tgt_sf, "
            "a.source_id AS src_source_id, b.source_id AS tgt_source_id",
            cv=cope_id,
        )
        edges = []
        async for record in result:
            props = dict(record["props"])
            edges.append({
                "edge_sf": record["edge_sf"],
                "type": record["rel_type"],
                "props": props,
                "source_id": props.get("source_id"),
                "src_sf": record["src_sf"],
                "tgt_sf": record["tgt_sf"],
                "src_source_id": record["src_source_id"],
                "tgt_source_id": record["tgt_source_id"],
            })
        return edges


# ═══ 节点对齐 ═══

async def _alignCopeNodes(driver, cope_id: str, nodes: list[dict], DateUtils) -> dict:
    """遍历副本节点，逐条对齐。全链路 snowflake。

    有 source_id → 双向同步：原始←拉→副本（orig↔cope）。
    无 source_id → 在原始图中创建对应节点并回写 source_id。
    """
    updated = 0
    created = 0
    async with driver.session() as session:
        for nd in nodes:
            src_sf = nd["source_id"]
            if src_sf is not None and src_sf != "":
                orig = await _getOriginalNode(session, src_sf)
                if orig is None:
                    continue
                # 方向① orig → cope
                pull_props = _diffNewProps(orig["props"], nd["props"])
                if pull_props:
                    await _copeSetNodeProps(session, nd["sf"], pull_props)
                    updated += 1
                # 方向② cope → orig
                push_props = _diffCopeToOrig(nd["props"], orig["props"])
                if push_props:
                    push_props.pop("copy_version", None)
                    push_props.pop("source_id", None)
                    await _setOrigNodeProps(session, src_sf, push_props)
            else:
                # 无原始节点 → 在原始图中创建
                clean = _stripCopeProps(nd["props"])
                clean.pop("copy_version", None)
                clean.pop("source_id", None)
                now = DateUtils.timestamp()
                clean.setdefault("create_time", now)
                clean["update_time"] = now
                labels = [lb for lb in nd["labels"] if lb]
                labels_str = ":".join(labels) if labels else ""
                new_sf = await _createOrigNode(session, labels_str, clean)
                await _copeSetNodeProp(session, nd["sf"], "source_id", new_sf)
                created += 1
    return {"updated": updated, "created": created}


# ═══ 边对齐 ═══

async def _alignCopeEdges(driver, cope_id: str, edges: list[dict], DateUtils) -> dict:
    """遍历副本边，逐条对齐。全链路 snowflake。"""
    updated = 0
    created = 0
    async with driver.session() as session:
        for ed in edges:
            src_sf = ed["source_id"]
            if src_sf is not None and src_sf != "":
                orig_props = await _getOriginalEdgeProps(session, src_sf)
                if orig_props is None:
                    continue
                pull_props = _diffNewProps(orig_props, ed["props"])
                if pull_props:
                    await _copeSetEdgeProps(session, ed["edge_sf"], pull_props)
                    updated += 1
                push_props = _diffCopeToOrig(ed["props"], orig_props)
                if push_props:
                    push_props.pop("copy_version", None)
                    push_props.pop("source_id", None)
                    await _setOrigEdgeProps(session, src_sf, push_props)
            else:
                src_source_sf = ed.get("src_source_id")
                tgt_source_sf = ed.get("tgt_source_id")
                if src_source_sf is None or tgt_source_sf is None:
                    continue
                src_orig = await _getOriginalNode(session, src_source_sf)
                tgt_orig = await _getOriginalNode(session, tgt_source_sf)
                if src_orig is None or tgt_orig is None:
                    continue
                clean = _stripCopeProps(ed["props"])
                clean.pop("copy_version", None)
                clean.pop("source_id", None)
                now = DateUtils.timestamp()
                clean.setdefault("create_time", now)
                clean["update_time"] = now
                safe_type = ed["type"].replace("`", "")
                new_edge_sf = await _createOrigEdge(session, src_source_sf, tgt_source_sf, safe_type, clean)
                await _copeSetEdgeProp(session, ed["edge_sf"], "source_id", new_edge_sf)
                created += 1
    return {"updated": updated, "created": created}


# ═══ 低层原子操作 ═══

async def _getOriginalNode(session, snowflake_id: int) -> dict | None:
    """按 snowflake_id 查原始节点。返回 {sf, labels, props} 或 None。"""
    result = await session.run(
        "MATCH (n) WHERE n.snowflake_id = $sf RETURN n.snowflake_id AS sf, labels(n) AS labels, properties(n) AS props",
        sf=int(snowflake_id),
    )
    rec = await result.single()
    if rec is None:
        return None
    return {"sf": rec["sf"], "labels": list(rec["labels"]), "props": dict(rec["props"])}


async def _getOriginalEdgeProps(session, snowflake_id: int) -> dict | None:
    """按 snowflake_id 查原始边属性。返回 props dict 或 None。"""
    result = await session.run(
        "MATCH ()-[r]->() WHERE r.snowflake_id = $sf RETURN properties(r) AS props",
        sf=int(snowflake_id),
    )
    rec = await result.single()
    if rec is None:
        return None
    return dict(rec["props"])


async def _copeSetNodeProps(session, node_sf: int, new_props: dict) -> None:
    """增量更新节点属性（按 snowflake_id）。"""
    await session.run(
        "MATCH (n) WHERE n.snowflake_id = $sf SET n += $props",
        sf=node_sf, props=new_props,
    )


async def _copeSetNodeProp(session, node_sf: int, key: str, value) -> None:
    """设置单个节点属性（按 snowflake_id）。"""
    await session.run(
        f"MATCH (n) WHERE n.snowflake_id = $sf SET n.`{key}` = $val",
        sf=node_sf, val=value,
    )


async def _copeSetEdgeProps(session, edge_sf: int, new_props: dict) -> None:
    """增量更新副本边属性（按 snowflake_id）。"""
    await session.run(
        "MATCH ()-[r]->() WHERE r.snowflake_id = $sf SET r += $props",
        sf=edge_sf, props=new_props,
    )


async def _setOrigNodeProps(session, orig_sf: int, props: dict) -> None:
    """增量更新原始节点属性（按 snowflake_id）。写入前已由调用方移除 copy_version。"""
    await session.run(
        "MATCH (n) WHERE n.snowflake_id = $sf SET n += $props",
        sf=orig_sf, props=props,
    )


async def _setOrigEdgeProps(session, orig_sf: int, props: dict) -> None:
    """增量更新原始边属性（按 snowflake_id）。写入前已由调用方移除 copy_version。"""
    await session.run(
        "MATCH ()-[r]->() WHERE r.snowflake_id = $sf SET r += $props",
        sf=orig_sf, props=props,
    )


async def _copeSetEdgeProp(session, edge_sf: int, key: str, value) -> None:
    """设置单个边属性（按 snowflake_id）。"""
    await session.run(
        f"MATCH ()-[r]->() WHERE r.snowflake_id = $sf SET r.`{key}` = $val",
        sf=edge_sf, val=value,
    )


async def _createOrigNode(session, labels_str: str, props: dict) -> int:
    """创建原始节点（分配 snowflake_id），返回 snowflake_id。"""
    from business.tool.snowflake import SnowflakeGenerator
    sf = SnowflakeGenerator(worker_id=1, datacenter_id=1).next_id()
    props["snowflake_id"] = sf
    label_clause = f":{labels_str}" if labels_str else ""
    result = await session.run(
        f"CREATE (n{label_clause}) SET n = $props RETURN n.snowflake_id AS new_sf",
        props=props,
    )
    rec = await result.single()
    return rec["new_sf"]


async def _createOrigEdge(session, src_sf: int, tgt_sf: int, rel_type: str, props: dict) -> int:
    """在原始图中两节点间建边（端点用 snowflake_id），返回边 snowflake_id。"""
    from business.tool.snowflake import SnowflakeGenerator
    esf = SnowflakeGenerator(worker_id=1, datacenter_id=1).next_id()
    props["snowflake_id"] = esf
    result = await session.run(
        f"MATCH (a) WHERE a.snowflake_id = $ssf MATCH (b) WHERE b.snowflake_id = $tsf "
        f"CREATE (a)-[r:`{rel_type}`]->(b) SET r = $props RETURN r.snowflake_id AS new_sf",
        ssf=src_sf, tsf=tgt_sf, props=props,
    )
    rec = await result.single()
    return rec["new_sf"]


# ═══ 纯数据工具函数 ═══

def _diffNewProps(orig_props: dict, cope_props: dict) -> dict:
    """比较原始属性和副本属性，返回原始中有但副本没有（或值不同）的字段。

    排除 cope 专属字段（_COPE_RESERVED_KEYS）。原始为基准，新增或值不同的字段均用原始值。
    """
    new_props = {}
    for k, v in orig_props.items():
        if k in _COPE_RESERVED_KEYS:
            continue
        if v is None or v == "":
            continue
        if k not in cope_props:
            new_props[k] = v
        elif cope_props[k] != v:
            new_props[k] = v
    return new_props


def _diffCopeToOrig(cope_props: dict, orig_props: dict) -> dict:
    """比较副本属性和原始属性，返回副本中有但原始无（或值不同）的字段。

    排除 cope 专属字段（_COPE_RESERVED_KEYS）和 copy_version。
    用于将副本修改推送回原始图。
    """
    new_props = {}
    for k, v in cope_props.items():
        if k in _COPE_RESERVED_KEYS:
            continue
        if v is None or v == "":
            continue
        if k not in orig_props:
            new_props[k] = v
        elif orig_props.get(k) != v:
            new_props[k] = v
    return new_props


def _stripCopeProps(props: dict) -> dict:
    """去除副本专属字段，返回干净的属性字典。"""
    return {k: v for k, v in props.items() if k not in _COPE_RESERVED_KEYS}


# ═══════════════════════════════════════════════════════════════════
# 对比差异 — 副本 vs 原始 全面对比
# ═══════════════════════════════════════════════════════════════════

def _diffProps(cope_props: dict, orig_props: dict) -> list[dict]:
    """逐属性对比副本和原始属性，返回差异列表。

    纯数据函数，不涉及图数据库操作。排除 _COPE_RESERVED_KEYS 中的字段。
    """
    diffs = []
    all_keys = set(cope_props.keys()) | set(orig_props.keys())
    for k in sorted(all_keys):
        if k in _COPE_RESERVED_KEYS:
            continue
        cv = cope_props.get(k)
        ov = orig_props.get(k)
        if cv == ov:
            continue
        if ov is None or ov == "":
            kind = "added"
        elif cv is None or cv == "":
            kind = "removed"
        else:
            kind = "modified"
        diffs.append({
            "field": k,
            "cope_val": _serializeVal(cv),
            "orig_val": _serializeVal(ov),
            "kind": kind,
        })
    return diffs


async def cope_diff(cope_id: str) -> dict:
    """对比副本数据和原始数据的差异。

    逐节点、逐边比较副本空间与原始图的属性差异。
    只关注副本空间中的数据：有 source_id → 逐属性对比；无 source_id → 标记为「仅副本」。

    Returns:
        {ok, cope_id, nodes, edges, summary}
    """
    from infrastructure.graph.neo4j import get_driver

    driver = await get_driver()

    # 查副本空间全量节点和边
    cope_nodes = await _queryCopeNodes(driver, cope_id)
    cope_edges = await _queryCopeEdges(driver, cope_id)

    # 统计计数器
    nodes_with_diff = 0
    nodes_only_cope = 0
    edges_with_diff = 0
    edges_only_cope = 0

    node_diffs = []
    edge_diffs = []

    async with driver.session() as session:
        # ── 逐节点对比 ──
        for cope_node in cope_nodes:
            diff_entry = await _diffOneNode(session, cope_node)
            node_diffs.append(diff_entry)
            if not diff_entry["has_diff"]:
                continue
            if diff_entry["diffs"] and diff_entry["diffs"][0]["kind"] == "only_cope":
                nodes_only_cope += 1
            else:
                nodes_with_diff += 1

        # ── 逐边对比 ──
        for cope_edge in cope_edges:
            diff_entry = await _diffOneEdge(session, cope_edge)
            edge_diffs.append(diff_entry)
            if not diff_entry["has_diff"]:
                continue
            if diff_entry["diffs"] and diff_entry["diffs"][0]["kind"] == "only_cope":
                edges_only_cope += 1
            else:
                edges_with_diff += 1

    return {
        "ok": True,
        "cope_id": cope_id,
        "nodes": node_diffs,
        "edges": edge_diffs,
        "summary": {
            "total_nodes": len(cope_nodes),
            "total_edges": len(cope_edges),
            "nodes_with_diff": nodes_with_diff,
            "edges_with_diff": edges_with_diff,
            "nodes_only_cope": nodes_only_cope,
            "edges_only_cope": edges_only_cope,
        },
    }


async def _diffOneNode(session, cope_node: dict) -> dict:
    """对比单个副本节点与原始节点的属性差异。

    输入 cope_node = {sf, labels, props, source_id}。
    返回 {sf, name, labels, source_id, diffs, has_diff}。
    """
    node_sf = cope_node["sf"]
    node_props = cope_node["props"]
    node_source_id = cope_node["source_id"]
    node_name = node_props.get("name", "") or node_props.get("code", "") or str(node_sf)

    if node_source_id is None or node_source_id == "":
        # 无 source_id → 纯副本新增节点
        return {
            "sf": str(node_sf),
            "name": node_name,
            "labels": cope_node["labels"],
            "source_id": "",
            "diffs": [{"field": "(节点)", "cope_val": node_name, "orig_val": "(无原始对应)", "kind": "only_cope"}],
            "has_diff": True,
        }

    # 有 source_id → 查原始节点并逐属性对比
    orig_node = await _getOriginalNode(session, node_source_id)
    if orig_node is None:
        return {
            "sf": str(node_sf),
            "name": node_name,
            "labels": cope_node["labels"],
            "source_id": str(node_source_id),
            "diffs": [{"field": "(节点)", "cope_val": "副本存在", "orig_val": "原始已删除", "kind": "only_cope"}],
            "has_diff": True,
        }

    field_diffs = _diffProps(node_props, orig_node["props"])
    return {
        "sf": str(node_sf),
        "name": node_name,
        "labels": cope_node["labels"],
        "source_id": str(node_source_id),
        "diffs": field_diffs,
        "has_diff": len(field_diffs) > 0,
    }


async def _diffOneEdge(session, cope_edge: dict) -> dict:
    """对比单个副本边与原始边的属性差异。

    输入 cope_edge = {edge_sf, type, props, source_id, src_sf, tgt_sf, ...}。
    返回 {edge_sf, type, source_id, src_sf, tgt_sf, diffs, has_diff}。
    """
    edge_sf = cope_edge["edge_sf"]
    edge_type = cope_edge["type"]
    edge_props = cope_edge["props"]
    edge_source_id = cope_edge["source_id"]

    if edge_source_id is None or edge_source_id == "":
        # 无 source_id → 纯副本新增边
        return {
            "edge_sf": str(edge_sf),
            "type": edge_type,
            "source_id": "",
            "src_sf": str(cope_edge["src_sf"]),
            "tgt_sf": str(cope_edge["tgt_sf"]),
            "diffs": [{"field": "(边)", "cope_val": edge_type, "orig_val": "(无原始对应)", "kind": "only_cope"}],
            "has_diff": True,
        }

    # 有 source_id → 查原始边并逐属性对比
    orig_props = await _getOriginalEdgeProps(session, edge_source_id)
    if orig_props is None:
        return {
            "edge_sf": str(edge_sf),
            "type": edge_type,
            "source_id": str(edge_source_id),
            "src_sf": str(cope_edge["src_sf"]),
            "tgt_sf": str(cope_edge["tgt_sf"]),
            "diffs": [{"field": "(边)", "cope_val": "副本存在", "orig_val": "原始已删除", "kind": "only_cope"}],
            "has_diff": True,
        }

    field_diffs = _diffProps(edge_props, orig_props)
    return {
        "edge_sf": str(edge_sf),
        "type": edge_type,
        "source_id": str(edge_source_id),
        "src_sf": str(cope_edge["src_sf"]),
        "tgt_sf": str(cope_edge["tgt_sf"]),
        "diffs": field_diffs,
        "has_diff": len(field_diffs) > 0,
    }


def _serializeVal(v) -> str:
    """序列化属性值为字符串，供前端展示。"""
    if v is None:
        return ""
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, dict):
        import json
        return json.dumps(v, ensure_ascii=False)
    return str(v)


# ═══════════════════════════════════════════════════════════════════
# 差异应用 — 将选中的差异项写入原始图
# ═══════════════════════════════════════════════════════════════════

async def cope_diff_apply(cope_id: str, selected: list[dict]) -> dict:
    """将选中的差异项应用到原始数据（薄层调度，不做具体逻辑）。

    Args:
        cope_id: 副本ID
        selected: [{sf, field?, cope_val, kind, type: "node"|"edge"}, ...]

    Returns:
        {ok, applied_count, details}
    """
    from infrastructure.graph.neo4j import get_driver

    driver = await get_driver()
    applied = 0
    details = []

    async with driver.session() as session:
        for item in selected:
            item_type = item.get("type", "node")
            if item_type == "node":
                applied += await _applyNodeDiffItem(session, item, cope_id, details)
            elif item_type == "edge":
                applied += await _applyEdgeDiffItem(session, item, cope_id, details)

    return {
        "ok": True,
        "applied_count": applied,
        "details": details,
    }


async def _applyNodeDiffItem(session, item: dict, cope_id: str, details: list) -> int:
    """应用单个节点差异项到原始图。返回 applied 计数（0 或 1）。"""
    field_name = item.get("field", "")
    field_kind = item.get("kind", "")

    # 雪花ID统一转int，失败则跳过
    node_sf_int = _toIntOrNone(item.get("sf"))
    if node_sf_int is None:
        return 0

    # 查副本节点 → 取 source_id
    node_rec = await (await session.run(
        "MATCH (n) WHERE n.snowflake_id = $sf AND n.copy_version = $cv "
        "RETURN properties(n) AS props",
        sf=node_sf_int, cv=cope_id,
    )).single()
    if node_rec is None:
        return 0

    node_props = dict(node_rec["props"])
    orig_sf = node_props.get("source_id")

    if orig_sf is None or orig_sf == "":
        # 副本新建节点，无原始对应 → 在原始图创建并回写 source_id
        return await _createOrigFromCopeNode(session, node_sf_int, node_props, cope_id, details)

    if field_kind == "removed":
        details.append(f"节点字段删除跳过: {field_name}（保护原始数据）")
        return 0

    # added / modified → 用副本值覆盖原始节点的指定字段
    field_val = _parseStrVal(item.get("cope_val", ""))
    await _setOrigNodeProps(session, orig_sf, {field_name: field_val})
    details.append(f"节点 {field_name}={item.get('cope_val', '')} → 原始节点 (sf={orig_sf})")
    return 1


async def _applyEdgeDiffItem(session, item: dict, cope_id: str, details: list) -> int:
    """应用单个边差异项到原始图。返回 applied 计数（0 或 1）。"""
    field_name = item.get("field", "")
    field_kind = item.get("kind", "")

    # 雪花ID统一转int，失败则跳过
    edge_sf_int = _toIntOrNone(item.get("sf"))
    if edge_sf_int is None:
        return 0

    # 查副本边 → 取 source_id
    edge_rec = await (await session.run(
        "MATCH ()-[r]->() WHERE r.snowflake_id = $sf AND r.copy_version = $cv "
        "RETURN properties(r) AS props",
        sf=edge_sf_int, cv=cope_id,
    )).single()
    if edge_rec is None:
        return 0

    edge_props = dict(edge_rec["props"])
    orig_edge_sf = edge_props.get("source_id")

    if orig_edge_sf is None or orig_edge_sf == "":
        # 副本新建边 → 在原始图中创建并回写 source_id
        return await _createOrigFromCopeEdge(session, edge_sf_int, edge_props, cope_id, details)

    if field_kind == "removed":
        details.append(f"边字段删除跳过: {field_name}（保护原始数据）")
        return 0

    # added / modified → 用副本值覆盖原始边的指定字段
    field_val = _parseStrVal(item.get("cope_val", ""))
    await _setOrigEdgeProps(session, orig_edge_sf, {field_name: field_val})
    details.append(f"边 {field_name}={item.get('cope_val', '')} → 原始边 (sf={orig_edge_sf})")
    return 1


async def _createOrigFromCopeNode(session, node_sf_int: int, cope_props: dict, cope_id: str, details: list) -> int:
    """在原始图中创建与副本节点对应的新节点，回写 source_id。返回 1。"""
    from business.tool.dateUtils import DateUtils

    # 构建原始节点属性（去除副本专属字段）
    clean_props = _stripCopeProps(cope_props)
    clean_props.pop("copy_version", None)
    clean_props.pop("source_id", None)
    now = DateUtils.timestamp()
    clean_props.setdefault("create_time", now)
    clean_props["update_time"] = now

    # 取副本节点的 labels 用于原始节点
    lbl_result = await session.run(
        "MATCH (n) WHERE n.snowflake_id = $sf RETURN labels(n) AS labels",
        sf=node_sf_int,
    )
    lbl_rec = await lbl_result.single()
    labels = list(lbl_rec["labels"]) if lbl_rec else []
    labels_str = ":".join(labels) if labels else ""

    new_sf = await _createOrigNode(session, labels_str, clean_props)
    # 回写 source_id 到副本节点
    await _copeSetNodeProp(session, node_sf_int, "source_id", new_sf)
    details.append(f"节点 {cope_props.get('name', node_sf_int)} → 原始图新建 (sf={new_sf})")
    return 1


async def _createOrigFromCopeEdge(session, edge_sf_int: int, edge_props: dict, cope_id: str, details: list) -> int:
    """在原始图中创建与副本边对应的新边，回写 source_id。返回 1。"""
    from business.tool.dateUtils import DateUtils

    # 查两端副本节点的 source_id 以定位原始端点
    ep_rec = await (await session.run(
        "MATCH (a)-[r]->(b) WHERE r.snowflake_id = $sf "
        "RETURN a.source_id AS src_orig, b.source_id AS tgt_orig, type(r) AS rt",
        sf=edge_sf_int,
    )).single()

    if ep_rec is None or not ep_rec["src_orig"] or not ep_rec["tgt_orig"]:
        details.append(f"边跳过: 无法定位原始端点 (sf={edge_sf_int})")
        return 0

    # 构建原始边属性（去除副本专属字段）
    clean_props = _stripCopeProps(edge_props)
    clean_props.pop("copy_version", None)
    clean_props.pop("source_id", None)
    now = DateUtils.timestamp()
    clean_props.setdefault("create_time", now)
    clean_props["update_time"] = now

    new_esf = await _createOrigEdge(session, ep_rec["src_orig"], ep_rec["tgt_orig"], ep_rec["rt"], clean_props)
    # 回写 source_id 到副本边
    await _copeSetEdgeProp(session, edge_sf_int, "source_id", new_esf)
    details.append(f"边 → 原始图新建 (sf={new_esf})")
    return 1


def _parseStrVal(val: str):
    """尝试将字符串还原为数值类型。纯数字→int/float，否则保持字符串。"""
    if not isinstance(val, str) or not val:
        return val
    # 尝试 int
    try:
        return int(val)
    except (ValueError, OverflowError):
        pass
    # 尝试 float
    try:
        return float(val)
    except (ValueError, OverflowError):
        pass
    return val


def _toIntOrNone(val) -> int | None:
    """安全将值转为 int，失败返回 None。雪花ID统一转换入口。"""
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError, OverflowError):
        return None
