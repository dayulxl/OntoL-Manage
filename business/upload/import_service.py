"""实体导入服务 — 将解析后的实体/关系写入图数据库（Memgraph/Neo4j）。

所有节点和边统一 MERGE，标注 ontoL_verification_state = "0"。
"""
from typing import Any

from business.ontology import get_inherited_fields
from business.ontology.system_fields import mirror_template_fields
from business.tool.snowflake import SnowflakeGenerator

# ont_type → Memgraph label 映射（全系统唯一来源）
TYPE_TO_LABEL = {
    "M_ENTITY": "Entity",
    "M_BEHAVIOR": "Behavior",
    "M_RULE": "Rule",
    "M_SCENE": "Scene",
    "M_ACTOR": "Actor",
    "M_EXCEPTION": "Exception",
    "M_QUALITY": "Quality",
    "M_EVENT": "Event",
    "M_TEMPLATE": "Template",
    "M_ROOT": "Entity",
    "M_BASE_ONTOLOGY": "Entity",
}

async def import_entities_to_graph(
    entities: list[dict],
    relationships: list[dict],
    filename: str = "",
    log_id: str = "",
) -> dict[str, Any]:
    """将实体和关系导入图数据库。

    统一 MERGE by name，所有节点和边写入 ontoL_verification_state = "0"。
    若提供 log_id，每完成一个节点/边即更新 ontol_upload_log.import_progress。
    """
    filled_fields_count = 0
    edges_created = 0
    nodes_created = 0
    empty_fields_removed = 0
    total_entities = len(entities)
    total_rels = len(relationships)

    def _sync_progress(stage: str, done: int, total: int):
        """同步写入导入进度到 ontol_upload_log。"""
        if not log_id:
            return
        import json
        from infrastructure.db.base_repo import BaseRepository
        from infrastructure.db.db_driver import get_driver as _gd
        from business.tool.dateUtils import DateUtils
        _ur = BaseRepository(_gd(), "ontol_upload_log", pk="id", soft_delete=False)
        _ur.update_sync(log_id, {
            "import_progress": json.dumps({"stage": stage, "done": done, "total": total}, ensure_ascii=False),
            "nodes_created": nodes_created,
            "edges_created": edges_created,
            "update_time": DateUtils.now(),
        })

    # [FEAT] 清理 Step 2 注入的内部元数据，避免写入图数据库
    for ent in entities:
        for key in ("_graph_status", "_existing_node_id", "_diff"):
            ent.pop(key, None)
            (ent.get("properties") or {}).pop(key, None)
        # [FEAT] 全自动导入/三元组解析的数据都是基础节点，禁止带 copy_version
        (ent.get("properties") or {}).pop("copy_version", None)

    from business.reasoning.forward_reason.graph_ops import merge_node, merge_edge_by_name, count_nodes

    # ── 1. 为每个节点分配 snowflake_id ──
    sf_gen = SnowflakeGenerator(worker_id=1, datacenter_id=1)
    for ent in entities:
        props = ent.get("properties") or {}
        # 如果 LLM 已生成临时 id，保留来去重用；否则直接分配
        props["snowflake_id"] = sf_gen.next_id()
        props.pop("id", None)  # 删除 LLM 临时 id

    # ── 1b. 为每条边分配 snowflake_id ──
    for rel in relationships:
        rel_props = rel.get("properties") or {}
        rel_props["snowflake_id"] = sf_gen.next_id()

    # ── 3. 删除空值/无意义字段 ──
    _meaningless = {None, "", " ", "-", "/", "null", "None", "—", "——", "无", "N/A", "n/a", "NA"}
    for ent in entities:
        props = ent.get("properties") or {}
        empty_keys = []
        for k, v in list(props.items()):
            if not v and v != 0 and v != 0.0 and v is not False:
                empty_keys.append(k)
            elif isinstance(v, str) and v.strip() in _meaningless:
                empty_keys.append(k)
        for k in empty_keys:
            del props[k]
            empty_fields_removed += 1

    # ── 5. 统一创建/更新节点（不区分新建/已有，统一 MERGE）──
    for ent in entities:
        name = str(ent.get("name") or "").strip()
        ont_type = str(ent.get("ont_type") or "M_ENTITY").strip()
        props = ent.get("properties") or {}
        if not name:
            continue
        if "name" not in props:
            props["name"] = name

        # [FEAT] 所有节点标注审核状态，默认 0
        props["ontoL_verification_state"] = "0"
        # 数据来源标注 — ontoL_source_type: 0=大模型生成, 1=数据抽取
        if not props.get("ontoL_source_type"):
            props["ontoL_source_type"] = "0"
        if not props.get("ontoL_source_desc"):
            props["ontoL_source_desc"] = ""
        # [FEAT] 标注业务领域编码 — 从实体 domain_code 写入图节点 domain 属性
        domain_code = str(ent.get("domain_code") or "").strip()
        props["domain"] = domain_code

        # 补全缺失字段
        inherited = get_inherited_fields(ont_type)
        if inherited:
            for code, finfo in inherited.items():
                if props.get(code) is None or props.get(code) == "":
                    default_val = finfo.get("default") or ""
                    if default_val:
                        props[code] = default_val
                        filled_fields_count += 1
                    elif finfo.get("required", "0") == "1":
                        props[code] = ""
                        filled_fields_count += 1

        mirror_template_fields(props, inherited)

        node_label = TYPE_TO_LABEL.get(ont_type, "Entity")
        await merge_node(name, props, ont_type, [node_label])
        nodes_created += 1
        # 每完成一个节点，更新进度
        _sync_progress("nodes", nodes_created, total_entities)

    # ── 6. 统一创建/更新关系 ──
    for rel in relationships:
        subj = str(rel.get("start_node_id") or rel.get("subject") or "").strip()
        pred = str(rel.get("type") or rel.get("predicate") or "").strip()
        obj = str(rel.get("end_node_id") or rel.get("object") or "").strip()
        if not subj or not pred or not obj:
            continue

        rel_props = rel.get("properties") or {}
        # [FEAT] 所有边标注审核状态，默认 0
        rel_props["ontoL_verification_state"] = "0"
        # 数据来源标注 — ontoL_source_type: 0=大模型生成, 1=数据抽取
        if not rel_props.get("ontoL_source_type"):
            rel_props["ontoL_source_type"] = "0"
        if not rel_props.get("ontoL_source_desc"):
            rel_props["ontoL_source_desc"] = ""
        # [FIX] type 作为显式属性存入
        if "type" not in rel_props or not rel_props.get("type"):
            rel_props["type"] = pred

        mirror_template_fields(rel_props, get_inherited_fields(pred))

        await merge_edge_by_name(subj, obj, pred, rel_props)
        edges_created += 1
        _sync_progress("edges", edges_created, total_rels)

    # ── 统计 ──
    total_nodes = await count_nodes()

    return {
        "filename": filename,
        "nodes_created": nodes_created,
        "nodes_total": total_nodes,
        "edges_created": edges_created,
        "entity_count": len(entities),
        "empty_fields_removed": empty_fields_removed,
        "filled_fields": filled_fields_count,
    }
