"""
本体建模 API 路由
----------------
提供图数据库（Memgraph/Neo4j）的节点/关系 CRUD、Schema 发现和图遍历接口。
"""
import asyncio
from typing import Optional
from pathlib import Path as _Path
import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile, File
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from common.exceptions.base import InfrastructureError
from business.security.auth_service import load_permissions, verify_token
from infrastructure.db.user_repo import find_user_by_id

# 业务层导入 — 路由只做参数解析 + 调用 + 格式化响应
from business.ontology import get_inherited_fields as _get_inherited_fields
from business.dynamic_constant.attr_data_type_const import DATA_TYPE_DEFAULT, DATA_TYPE_LABEL_CN, DATA_TYPE_CODES
from business.dynamic_constant.source_data_status_const import (
    STATUS_DEFAULT as COPE_STATUS_DEFAULT,
    STATUS_LABEL_CN,
    STATUS_CODES,
)
from business.tool.snowflake import SnowflakeGenerator as _SnowflakeGenerator

router = APIRouter(tags=["Ontology"])


async def _scene_actor(request: Request, permission: str) -> str:
    """场景管理独立鉴权，避免依赖当前未启用的全局认证中间件。"""
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer ") or not authorization[7:].strip():
        raise HTTPException(status_code=401, detail="未提供认证凭证")
    payload = verify_token(authorization[7:].strip())
    user_id = str((payload or {}).get("user_id") or "").strip()
    if not user_id:
        raise HTTPException(status_code=401, detail="Token 无效或缺少用户主体")
    user = await asyncio.to_thread(find_user_by_id, user_id)
    if not user or str(user.get("status", "0")) != "1":
        raise HTTPException(status_code=401, detail="用户不存在或已停用")
    permissions = await load_permissions(user_id)
    if "*" not in permissions and permission not in permissions:
        raise HTTPException(status_code=403, detail="没有执行该场景管理操作的权限")
    return user_id


# =========================================================================
# Pydantic 模型
# =========================================================================

class NodeCreate(BaseModel):
    label: str = Field(..., description="节点标签", examples=["Entity"])
    properties: dict = Field(default_factory=dict, description="节点属性", examples=[{"name": "航母战斗群", "type": "海军编队"}])

class NodeUpdate(BaseModel):
    properties: dict = Field(..., description="要更新的属性")
    remove_keys: Optional[list[str]] = Field(default=None, description="要删除的属性 key 列表")

class EdgeCreate(BaseModel):
    source_id: int = Field(..., description="起始节点 ID")
    target_id: int = Field(..., description="目标节点 ID")
    rel_type: str = Field(..., description="关系类型", examples=["DEPLOYED_TO"])
    properties: Optional[dict] = Field(default_factory=dict, description="关系属性")

class CypherQuery(BaseModel):
    query: str = Field(..., description="只读 Cypher 语句")
    params: Optional[dict] = Field(default_factory=dict, description="查询参数")


# ── ontol_model / ontol_model_attr 请求体 ──

class OntolModelCreateBody(BaseModel):
    model_config = {"extra": "ignore"}

    code: str = Field(..., max_length=50, description="本体编码（唯一）")
    ontol_parent_id: Optional[str] = Field(None, max_length=32, description="父级模型ID")
    name: str = Field(..., max_length=50, description="本体名称")
    ontol_data_type: str = Field(..., max_length=4, description="本体类型：M1实体/M2行为/M3规则/M4场景/M5主体/M6异常/M7质量/ME事件/MT模板 边的类型")
    ontol_model_type: Optional[str] = Field(None, max_length=50, description="英文简写（不可重复）")
    ontol_model_status: str = Field("0", max_length=2, description="本体状态：0=启用中 1=已停用")
    ontol_model_desc: Optional[str] = Field(None, max_length=255, description="本体描述")

class OntolModelUpdateBody(BaseModel):
    model_config = {"extra": "ignore"}
    code: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=50)
    ontol_data_type: Optional[str] = Field(None, max_length=4)
    ontol_model_type: Optional[str] = Field(None, max_length=50)
    ontol_model_status: Optional[str] = Field(None, max_length=2)
    ontol_model_desc: Optional[str] = Field(None, max_length=255)
    ontol_parent_id: Optional[str] = Field(None, max_length=32)
    domain_synonym: Optional[str] = Field(None, max_length=500)  # [FEAT] 业务领域模板同义词

class OntolModelAttrCreateBody(BaseModel):
    model_config = {"extra": "ignore"}

    id: str = Field(..., max_length=32, description="属性ID（主键）")
    ontol_model_id: Optional[str] = Field(None, max_length=32)
    name: str = Field(..., max_length=50)
    code: str = Field(..., max_length=50)
    attr_data_type: str = Field(DATA_TYPE_DEFAULT, max_length=20)
    attr_length: Optional[str] = Field(None, max_length=10)
    attr_digit: Optional[str] = Field(None, max_length=10)
    attr_is_only: Optional[str] = Field("0", max_length=2)
    attr_cascade_colum: Optional[str] = Field(None, max_length=50)
    attr_data_source_flag: Optional[str] = Field(None, max_length=2)
    attr_data_source: Optional[str] = Field(None, max_length=255)
    attr_required: Optional[str] = Field("0", max_length=2)
    attr_default_value: Optional[str] = Field(None, max_length=500)
    attr_example_value: Optional[str] = Field(None, max_length=500)
    attr_is_system: Optional[str] = Field("0", max_length=2)
    attr_desc: Optional[str] = Field(None, max_length=500)
    attr_format: Optional[str] = Field("0", max_length=100)
    check: Optional[str] = Field(None, max_length=500)
    check_val: Optional[str] = Field(None, max_length=500)
    check_msg: Optional[str] = Field(None, max_length=500)

class OntolModelAttrUpdateBody(BaseModel):
    model_config = {"extra": "ignore"}

    name: Optional[str] = Field(None, max_length=50)
    code: Optional[str] = Field(None, max_length=50)
    attr_data_type: Optional[str] = Field(None, max_length=20)
    attr_length: Optional[str] = Field(None, max_length=10)
    attr_digit: Optional[str] = Field(None, max_length=10)
    attr_is_only: Optional[str] = Field(None, max_length=2)
    attr_cascade_colum: Optional[str] = Field(None, max_length=50)
    attr_data_source_flag: Optional[str] = Field(None, max_length=2)
    attr_data_source: Optional[str] = Field(None, max_length=255)
    attr_required: Optional[str] = Field(None, max_length=2)
    attr_default_value: Optional[str] = Field(None, max_length=500)
    attr_example_value: Optional[str] = Field(None, max_length=500)
    attr_is_system: Optional[str] = Field(None, max_length=2)
    attr_desc: Optional[str] = Field(None, max_length=500)
    attr_format: Optional[str] = Field(None, max_length=100)
    check: Optional[str] = Field(None, max_length=500)
    check_val: Optional[str] = Field(None, max_length=500)
    check_msg: Optional[str] = Field(None, max_length=500)


# =========================================================================
# 依赖注入
# =========================================================================

async def get_graph():
    """
    获取 GraphMemory 实例（惰性导入，避免启动时图数据库未就绪而崩溃）。
    """
    from infrastructure.graph.neo4j import get_driver
    from capabilities.memory.graph_memory import GraphMemory

    try:
        driver = await get_driver()
    except InfrastructureError:
        raise HTTPException(status_code=503, detail="Graph DB driver not initialized")
    return GraphMemory(driver)

async def get_ontology_repo():
    """获取 OntologyRepo 实例（注入 DatabaseDriver）。"""
    from infrastructure.db.ontology_repo import OntologyRepo
    from infrastructure.db.db_driver import get_driver
    try:
        backend = get_driver()
        return OntologyRepo(backend)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database not available: {e}")


# =========================================================================
# 历史记录辅助
# =========================================================================

async def _record_history(sf: str, action: str, context: dict, create_user: str = ""):
    """将图数据变更写入 ontol_data_his 历史表。"""
    from business.tool.uuid_gen import new_id
    record = {
        "id": new_id(),
        "node_id": str(sf),
        "action": action,
        "timestamp": DateUtils.isoFormat(),
        **context,
    }
    try:
        await _execute_scene(
            "INSERT INTO ontol_data_his (id, node_id, context, create_user) VALUES (?,?,?,?)",
            (record["id"], str(sf), json.dumps(record, ensure_ascii=False), create_user),
        )
    except Exception:
        pass  # 历史记录失败不影响主流程


async def _bump_node_version(graph, sf: int, node_name: str = ""):
    """递增图节点版本号。sf = snowflake_id。"""
    try:
        from infrastructure.graph.neo4j import get_driver
        driver = await get_driver()
        async with driver.session() as session:
            # 读取当前版本号
            result = await session.run(
                "MATCH (n) WHERE n.snowflake_id = $sf "
                "RETURN coalesce(n.version, '0') AS ver, n.name AS name",
                sf=sf,
            )
            rec = await result.single()
            if rec:
                old_ver = int(rec["ver"]) if rec["ver"] and str(rec["ver"]).isdigit() else 0
                new_ver = str(old_ver + 1)
                await session.run(
                    "MATCH (n) WHERE n.snowflake_id = $sf SET n.version = $ver",
                    sf=sf, ver=new_ver,
                )
    except Exception:
        pass  # 版本号失败不影响主流程


# =========================================================================
# Schema
# =========================================================================

@router.get("/ontology/schema")
async def ontology_schema(graph=Depends(get_graph)):
    """获取图 Schema：所有标签、关系类型、节点和边计数。"""
    try:
        return await graph.get_schema()
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB query failed: {e}")


# =========================================================================
# Neighborhood — 图邻域查询
# =========================================================================

@router.get("/ontology/neighborhood/{node_id}")
async def get_neighborhood(node_id: int, depth: int = 1, direction: str = "all", copy_version: str = "", graph=Depends(get_graph)):
    """获取节点的图邻域。copy_version 非空→副本邻居，空→原始邻居。"""
    try:
        if direction == "downstream":
            if copy_version:
                return await graph.get_downstream_copy_neighborhood(node_id, depth=depth, copy_version=copy_version)
            return await graph.get_downstream_original_neighborhood(node_id, depth=depth)
        if copy_version:
            return await graph.get_copy_neighborhood(node_id, copy_version, depth=depth)
        return await graph.get_original_neighborhood(node_id, depth=depth)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB query failed: {e}")


# =========================================================================
# Node CRUD
# =========================================================================

@router.get("/ontology/nodes")
async def list_nodes(
    label: Optional[str] = None,
    limit: int = 100,
    keyword: Optional[str] = None,
    base_only: bool = False,
    copy_only: bool = False,
    ont_type: Optional[str] = None,
    graph=Depends(get_graph),
):
    """列出节点，支持按标签、关键词、本体类型(ont_type)过滤。base_only=True 仅返回基础数据（无 copy_version）；copy_only=True 仅返回副本数据。"""
    try:
        # [FEAT] 原始图默认只查实体本体 M_ENTITY（其余类型作为子本体经本体操作台挂靠），副本空间不过滤
        if base_only and not ont_type:
            ont_type = "M_ENTITY"
        return await graph.list_nodes(label=label, limit=min(limit, 500), keyword=keyword, base_only=base_only, copy_only=copy_only, ont_type=ont_type)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB query failed: {e}")


@router.get("/ontology/nodes/{node_id}/history")
async def get_node_history(node_id: int):
    """获取图节点的历史变更记录（ontol_data_his）。"""
    try:
        rows = await _query_scene(
            "SELECT * FROM ontol_data_his WHERE node_id=? AND delete_flag='0' ORDER BY create_time DESC LIMIT 50",
            (str(node_id),),
        )
        return rows
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"History query failed: {e}")


@router.get("/ontology/nodes/{node_id}/children")
async def list_node_children(node_id: int):
    """列出实体节点的子本体（R_CONTAINS 出边，ont_type != M_ENTITY）。"""
    from business.domain_model.domain_service import list_child_ontologies as _list
    try:
        return await _list(node_id)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB query failed: {e}")


@router.post("/ontology/nodes/{node_id}/attach")
async def attach_node_child(node_id: int, body: dict):
    """挂靠子本体到实体节点。body: {ont_type, name}。"""
    from business.domain_model.domain_service import attach_child_ontology as _attach
    ont_type = (body or {}).get("ont_type", "")
    name = (body or {}).get("name", "")
    if not ont_type or not name:
        raise HTTPException(status_code=400, detail="ont_type 和 name 为必填")
    try:
        return await _attach(node_id, ont_type, name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB query failed: {e}")


@router.get("/data-history")
async def list_data_history(
    keyword: Optional[str] = None,
    action: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
):
    """分页查询所有图数据变更记录（ontol_data_his），支持关键词和操作类型筛选。"""
    try:
        # 构建查询条件
        where_parts = ["h.delete_flag='0'"]
        params = []

        if action:
            # Python json.dumps 默认 : 后有空格 ("action": "create")，兼容两种格式
            where_parts.append("(h.context LIKE ? OR h.context LIKE ?)")
            params.append(f'%"action": "{action}"%')
            params.append(f'%"action":"{action}"%')

        if keyword:
            where_parts.append("(h.node_id LIKE ? OR h.context LIKE ?)")
            params.extend([f"%{keyword}%", f"%{keyword}%"])

        where_clause = " AND ".join(where_parts)

        # 查总数
        count_sql = f"SELECT COUNT(*) FROM ontol_data_his h WHERE {where_clause}"
        total_rows = await _query_scene(count_sql, tuple(params))
        total = total_rows[0]["COUNT(*)"] if total_rows else 0

        # 查列表
        list_sql = f"SELECT * FROM ontol_data_his h WHERE {where_clause} ORDER BY h.create_time DESC LIMIT ? OFFSET ?"
        rows = await _query_scene(list_sql, tuple(params) + (limit, offset))

        return {"rows": rows, "total": total, "limit": limit, "offset": offset}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Data history query failed: {e}")


@router.get("/ontology/nodes/{node_id}")
async def get_node(node_id: int, copy_version: str = "", graph=Depends(get_graph)):
    """获取节点详情及邻接关系。copy_version 非空时查副本节点。"""
    try:
        if copy_version:
            from business.reasoning.forward_reason.graph_ops import get_clone_by_snowflake_id as _get_clone_node
            node = await _get_clone_node(copy_version, node_id)
        else:
            node = await graph.get_node(node_id)
        if node is None:
            raise HTTPException(status_code=404, detail=f"Node {node_id} not found")
        return node
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB query failed: {e}")


@router.post("/ontology/nodes", status_code=201)
async def create_node(body: NodeCreate, graph=Depends(get_graph)):
    """创建节点，自动生成雪花 ID（64 位纯数字）。"""
    try:
        # 生成雪花 ID（去重）
        import time as _time
        sf = _SnowflakeGenerator(
            worker_id=(int(_time.time() * 1000) & 0x1F),
            datacenter_id=1,
        )
        # 查询已存在的节点 ID，避免冲突
        existing = await graph.execute_readonly_cypher("MATCH (n) WHERE n.snowflake_id IS NOT NULL RETURN n.snowflake_id AS sf LIMIT 5000")
        existing_ids = {r["sf"] for r in existing if isinstance(r.get("sf"), int)}
        snowflake_id = sf.next_id()
        while snowflake_id in existing_ids:
            snowflake_id = sf.next_id()

        props = dict(body.properties)
        props["snowflake_id"] = snowflake_id
        props["ontoL_snowflake_id"] = snowflake_id
        if props.get("ont_type"):
            props["ontoL_ont_type"] = props["ont_type"]

        result = await graph.create_node(body.label, props)
        # 记录历史
        await _record_history(str(result.get("id", "")), "create", {"label": body.label, "new_props": props})
        return result
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB create failed: {e}")


@router.put("/ontology/nodes/{node_id}")
async def update_node(node_id: int, body: NodeUpdate, graph=Depends(get_graph)):
    """更新节点属性。自动记录历史并递增版本号。删除的属性会被移除。"""
    try:
        # 先获取旧状态
        old_node = await graph.get_node(node_id)
        old_props = old_node["properties"] if old_node else {}
        new_props = body.properties

        # 只按前端显式标记的 remove_keys 删除，不全量对比（防止局部更新时误删未传字段）
        removed_keys = body.remove_keys if hasattr(body, 'remove_keys') and body.remove_keys else None
        node = await graph.update_node(node_id, new_props, remove_keys=removed_keys)
        if node is None:
            raise HTTPException(status_code=404, detail=f"Node {node_id} not found")

        # 记录历史（变更前后的差异）
        await _record_history(str(node_id), "update", {
            "old_props": old_props,
            "new_props": new_props,
            "removed_keys": removed_keys,
        })
        # 递增版本号
        await _bump_node_version(graph, node_id)
        return node
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB update failed: {e}")


@router.delete("/ontology/nodes/{node_id}")
async def delete_node(node_id: int, graph=Depends(get_graph)):
    """删除节点及其所有关系。删除前记录历史快照。"""
    try:
        # 删除前获取快照
        snapshot = await graph.get_node(node_id)
        if snapshot:
            await _record_history(str(node_id), "delete", {
                "snapshot": {"labels": snapshot["labels"], "properties": snapshot["properties"]},
            })
        ok = await graph.delete_node(node_id)
        if not ok:
            raise HTTPException(status_code=404, detail=f"Node {node_id} not found")
        return {"deleted": True, "node_id": node_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB delete failed: {e}")


# =========================================================================
# Edge CRUD
# =========================================================================

@router.post("/ontology/edges", status_code=201)
async def create_edge(body: EdgeCreate, graph=Depends(get_graph)):
    """创建关系。记录历史并递增源/目标节点版本号。"""
    try:
        from business.tool.snowflake import next_snowflake_id
        props = dict(body.properties or {})
        edge_id = next_snowflake_id()
        props["snowflake_id"] = edge_id
        props["ontoL_snowflake_id"] = edge_id
        result = await graph.create_edge(body.source_id, body.target_id, body.rel_type, props)
        # 记录历史
        await _record_history(str(result.get("source_id")), "edge_create", {
            "target_id": body.target_id,
            "rel_type": body.rel_type,
            "edge_props": props,
            "edge_id": result.get("id", ""),
        })
        # 递增双方版本号
        await _bump_node_version(graph, body.source_id)
        await _bump_node_version(graph, body.target_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB create edge failed: {e}")


@router.delete("/ontology/edges/{edge_id}")
async def delete_edge(edge_id: int, graph=Depends(get_graph)):
    """删除关系。记录历史快照并递增版本号。"""
    try:
        # 删除前获取边信息用于记录
        from infrastructure.graph.neo4j import get_driver
        source_id = 0; target_id = 0
        try:
            driver = await get_driver()
            async with driver.session() as session:
                r = await session.run(
                    "MATCH ()-[e]->() WHERE e.snowflake_id = $eid "
                    "RETURN type(e) AS rel_type, id(startNode(e)) AS src, id(endNode(e)) AS tgt",
                    eid=edge_id,
                )
                rec = await r.single()
                if rec:
                    source_id = rec["src"]
                    target_id = rec["tgt"]
                    await _record_history(str(source_id), "edge_delete", {
                        "target_id": target_id,
                        "rel_type": rec["rel_type"],
                        "edge_id": edge_id,
                    })
        except Exception:
            pass  # 记录失败不影响删除

        ok = await graph.delete_edge(edge_id)
        if not ok:
            raise HTTPException(status_code=404, detail=f"Edge {edge_id} not found")

        # 递增版本号
        if source_id: await _bump_node_version(graph, source_id)
        if target_id: await _bump_node_version(graph, target_id)
        return {"deleted": True, "edge_id": edge_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB delete edge failed: {e}")


class EdgeUpdate(BaseModel):
    properties: dict = Field(default_factory=dict, description="边的属性（完整替换）")


@router.put("/ontology/edges/{edge_id}")
async def update_edge(edge_id: int, body: EdgeUpdate, graph=Depends(get_graph)):
    """更新边的属性。"""
    try:
        result = await graph.update_edge(edge_id, body.properties or {})
        if not result:
            raise HTTPException(status_code=404, detail=f"Edge {edge_id} not found")
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB update edge failed: {e}")


@router.get("/ontology/edges")
async def list_edges(limit: int = 2000, base_only: bool = False, copy_only: bool = False, graph=Depends(get_graph)):
    """列出所有关系（边）。base_only=True 仅返回两端节点均无 copy_version 的边；copy_only=True 仅返回两端节点均为副本的边。"""
    try:
        return await graph.list_all_edges(limit=min(limit, 5000), base_only=base_only, copy_only=copy_only)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB query failed: {e}")


@router.get("/ontology/edges/{edge_id}")
async def get_edge(edge_id: int, copy_version: str = ""):
    """按 snowflake_id 查询单条边。copy_version 非空时查副本边。"""
    try:
        from business.reasoning.forward_reason.graph_ops import (
            get_edge_by_snowflake_id as _get_edge,
            get_clone_edge_by_snowflake_id as _get_clone_edge,
        )
        if copy_version:
            edge = await _get_clone_edge(copy_version, edge_id)
        else:
            edge = await _get_edge(edge_id)
        if edge is None:
            raise HTTPException(status_code=404, detail=f"Edge {edge_id} not found")
        return edge
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB get edge failed: {e}")




class InferOnNodesBody(BaseModel):
    node_ids: list[str] = Field(default_factory=list, description="节点 snowflake_id 列表")
    confidence: float = Field(default=0.0, description="置信度")
    copy_version: str = Field(default="", alias="cope_version", description="副本版本号")

    class Config:
        populate_by_name = True


@router.post("/infer-on-nodes")
async def infer_on_nodes(body: InferOnNodesBody):
    """调用内部图推理机 — 流式收集结果，返回 messages 数组给前端。"""
    from business.reasoning.forward_reason.forward_target_chain_reason import walk_edge_chain_by_mode

    # 解析 node_id：支持纯数字 Snowflake ID 或字符串 code
    async def _resolve_seed_id(raw: str) -> int | None:
        try:
            return int(raw)
        except ValueError:
            pass
        try:
            from infrastructure.graph.neo4j import get_driver
            driver = await get_driver()
            async with driver.session() as session:
                rec = await session.run(
                    "MATCH (n) WHERE n.code = $raw OR n.name = $raw "
                    "RETURN n.snowflake_id AS id LIMIT 1", raw=raw)
                row = await rec.single()
                return row["id"] if row else None
        except Exception:
            return None

    if not body.node_ids:
        return {"ok": False, "messages": ["❌ 未指定推理节点"]}

    seed_id = await _resolve_seed_id(body.node_ids[0])
    if seed_id is None:
        return {"ok": False, "messages": [f"❌ 无法找到节点: {body.node_ids[0]}"]}

    result = {"copy_version": "", "log": [], "nodes": [], "edge_cards": [], "error": None}
    try:
        async for event in walk_edge_chain_by_mode(
            copy_version=body.copy_version,
            cope_mode="02",
            init_node_id=str(seed_id),
            confidence_threshold=body.confidence,
        ):
            result["log"].append(event.message)
            if event.event == "done":
                result["copy_version"] = body.copy_version
            elif event.event == "edge_card":
                result["edge_cards"].append(event.data)
            elif event.event == "node_done":
                result["nodes"].append(event.data)
            elif event.event == "error":
                result["error"] = event.message
    except Exception as e:
        result["error"] = str(e)

    return {
        "ok": result["error"] is None,
        "messages": result["log"],
        "nodes": result["nodes"],
        "edge_cards": result.get("edge_cards", []),
        "copy_version": result["copy_version"],
        "clone_count": result["clone_count"],
        "edges_built": result["edges_built"],
    }


@router.get("/ontology/search")
async def search_nodes(keyword: str, limit: int = 20, base_only: bool = False, copy_version: str = "", graph=Depends(get_graph)):
    """按关键词搜索节点。copy_version 非空→副本，空→原始。"""
    try:
        if copy_version:
            return await graph.search_copy_nodes(keyword, copy_version, limit=min(limit, 100))
        if base_only:
            return await graph.search_original_nodes(keyword, limit=min(limit, 100))
        # 全量搜索：不区分原始/副本
        return await graph.search_nodes(keyword, limit=min(limit, 100))
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph DB search failed: {e}")


# =========================================================================
# Ontology Model CRUD (SQLite)
# =========================================================================

@router.get("/ontology-models")
async def list_ontology_models(
    keyword: Optional[str] = None,
    limit: int = 50,
    repo=Depends(get_ontology_repo),
):
    """获取本体模型树（含继承字段数）。"""
    try:
        if keyword:
            return await repo.search_models(keyword, limit=min(limit, 200))
        tree = await repo.get_full_tree_with_attrs()
        for node in tree:
            if not node.get("attributes"):
                inherited = _get_inherited_fields(node["id"])
                node["_inherited_count"] = len(inherited)
        return tree
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database query failed: {e}")


@router.get("/ontology-models/tree")
async def get_treeview_data(attr_mapping: str = "00", exclude_relations: bool = False):
    """前端树刷新接口 — 委托 business 层构建 js-treeview 格式树。"""
    from business.ontology.template_service import build_model_tree
    if attr_mapping == "01":
        return build_model_tree(
            table="ontol_domain_model", parent_col="domain_parent_id",
            desc_col="domain_description", attr_mapping="01",
            extra_cols="domain_level AS type_code, domain_synonym AS synonym, query_variant, ontol_model_id, db_dynamic_source, domain_parent_relation_type",
        )
    if attr_mapping == "02":
        return build_model_tree(
            table="ontol_feature_model", parent_col="feature_parent_id",
            desc_col="feature_description", attr_mapping="02",
        )
    return build_model_tree(
        table="ontol_model", parent_col="ontol_parent_id",
        desc_col="ontol_model_desc", attr_mapping="00",
        extra_cols="ontol_data_type AS type_code",
        exclude_relations=exclude_relations,
    )


@router.get("/ontology-models/stats")
async def ontology_models_stats(repo=Depends(get_ontology_repo)):
    """获取本体模型统计。"""
    try:
        return await repo.get_stats()
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database query failed: {e}")


@router.get("/ontology-models/search")
async def search_ontology_models(
    keyword: str,
    model_type: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 50,
    repo=Depends(get_ontology_repo),
):
    """搜索本体模型。"""
    try:
        if not model_type and not status:
            return await repo.search_models(keyword, limit=min(limit, 1000))
        from infrastructure.db.base_repo import BaseRepository
        from infrastructure.db.db_driver import get_driver
        temp = BaseRepository(get_driver(), "ontol_model", pk="id", soft_delete=True)
        where = {}
        if model_type:
            where["ontol_data_type"] = model_type
        if status:
            where["ontol_model_status"] = status
        return await temp.search(keyword, columns=["name", "ontol_model_desc"], where=where, limit=limit)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Search failed: {e}")


@router.get("/ontology-models/types/flat")
async def list_ontology_types_flat():
    """获取所有本体类型扁平列表（供下拉框使用），含字段数。"""
    from business.ontology.template_service import get_types_flat
    result = get_types_flat()
    result.sort(key=lambda x: (x["type_code"] or "", x["name"]))
    return result



# [FEAT] 模型导入 Excel 模板下载 — 静态路由必须在 {model_id} 之前（否则 "import-template" 被当成 model_id）
@router.get("/ontology-models/import-template")
async def download_model_import_template(attr_mapping: str = "00"):
    from business.tool.excel_handler import excel_response
    from business.upload.excel_service import generate_model_import_template
    tmp = generate_model_import_template(attr_mapping)
    suffix = "_本体" if attr_mapping == "00" else "_业务语义"
    return excel_response(tmp, f"模型导入模板{suffix}.xlsx")


# [FEAT] 模型批量导入 — 静态路由必须在 {model_id} 之前
@router.post("/ontology-models/import-models")
async def import_ontology_models_excel(
    file: UploadFile = File(...),
    attr_mapping: str = "00",
):
    from business.upload.excel_service import import_models_from_upload
    from business.ontology import clear_cache, clear_domain_cache
    try:
        result = import_models_from_upload(await file.read(), file.filename or "", attr_mapping)
        clear_cache()
        clear_domain_cache()
        return {"ok": True, **result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"导入失败: {e}")


@router.get("/ontology-models/{model_id}/inherited-fields")
async def get_model_inherited_fields(model_id: str):
    """获取指定本体模型的完整字段列表（含继承链：M_ROOT → ... → 当前模型）。"""
    from business.ontology.template_service import get_ontology_fields as _get_fields
    try:
        return _get_fields(model_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/domain-models/{domain_id}/inherited-fields")
async def get_domain_model_inherited_fields(domain_id: str):
    """获取指定业务领域模板的完整字段列表（含继承链：沿 domain_parent_id 上溯）。

    下级字段覆盖上级同 code 字段。
    """
    from business.ontology.template_service import get_domain_fields as _get
    try:
        return _get(domain_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/domain-models/generate-ontology")
async def generate_ontology():
    """一键生成本体：仅增量创建或更新图数据库原始本体数据。"""
    from gateway.middleware.auth import request_context

    if "*" not in request_context.get().get("permissions", []):
        raise HTTPException(status_code=403, detail="只有系统管理员可以生成本体")
    from business.domain_model.domain_service import generate_ontology_graph as _gen
    return await _gen()


# ═══════════════════════════════════════════════════════════════
# 字段标签映射 — 供前端侧边栏 code→name 转换
# ═══════════════════════════════════════════════════════════════

@router.get("/field-labels")
def get_field_labels():
    """返回本体字段 + 领域字段 + 模型类型 的 code→name 映射（全量，供前端缓存）。

    直接从 DB 读取，不走缓存，保证数据最新。
    """
    from infrastructure.db.ontology_repo import load_all_model_attrs, load_all_domain_attrs
    from infrastructure.db.db_driver import get_driver

    backend = get_driver()

    # ── ontol_model_attr code→name ──
    ontol_model_attr: dict[str, str] = {}
    for a in load_all_model_attrs():
        code = (a.get("code") or "").strip()
        name = (a.get("name") or "").strip()
        if code and code not in ontol_model_attr:
            ontol_model_attr[code] = name if name else code

    # ── ontol_domain_attr code→name ──
    ontol_domain_attr: dict[str, str] = {}
    for a in load_all_domain_attrs():
        code = (a.get("code") or "").strip()
        name = (a.get("name") or "").strip()
        if code and code not in ontol_domain_attr:
            ontol_domain_attr[code] = name if name else code

    # ── ontol_model code→name（节点/边的 ont_type 值如 M_ENTITY）──
    ontol_model: dict[str, str] = {}
    # fetchall_sync 返回 List[Row]，Row 是 dict-like
    rows = backend.fetchall_sync(
        "SELECT code, name FROM ontol_model WHERE delete_flag='0'"
    )
    for r in rows:
        c = (r.get("code") or "").strip()
        n = (r.get("name") or "").strip()
        if c and c not in ontol_model:
            ontol_model[c] = n if n else c

    # ── ontol_domain_model code→name（业务领域模板，如 DM_VESSEL→容器数据表）──
    ontol_domain_model: dict[str, str] = {}
    rows2 = backend.fetchall_sync(
        "SELECT code, name FROM ontol_domain_model WHERE delete_flag='0'"
    )
    for r in rows2:
        c2 = (r.get("code") or "").strip()
        n2 = (r.get("name") or "").strip()
        if c2 and c2 not in ontol_domain_model:
            ontol_domain_model[c2] = n2 if n2 else c2

    # ── ontol_feature_attr code→name ──
    ontol_feature_attr: dict[str, str] = {}
    for a in backend.fetchall_sync(
        "SELECT code, name FROM ontol_feature_attr WHERE delete_flag='0'"
    ):
        code3 = (a.get("code") or "").strip()
        name3 = (a.get("name") or "").strip()
        if code3 and code3 not in ontol_feature_attr:
            ontol_feature_attr[code3] = name3 if name3 else code3

    # ── ontol_feature_model code→name ──
    ontol_feature_model: dict[str, str] = {}
    for r3 in backend.fetchall_sync(
        "SELECT code, name FROM ontol_feature_model WHERE delete_flag='0'"
    ):
        c3 = (r3.get("code") or "").strip()
        n3 = (r3.get("name") or "").strip()
        if c3 and c3 not in ontol_feature_model:
            ontol_feature_model[c3] = n3 if n3 else c3

    # 基于数据内容计算版本哈希，数据变了→哈希变→前端自动刷新缓存
    import hashlib, json
    payload = json.dumps({
        "ontol_model_attr": ontol_model_attr,
        "ontol_domain_attr": ontol_domain_attr,
        "ontol_feature_attr": ontol_feature_attr,
        "ontol_model": ontol_model,
        "ontol_domain_model": ontol_domain_model,
        "ontol_feature_model": ontol_feature_model,
    }, sort_keys=True, ensure_ascii=False)
    _version = hashlib.md5(payload.encode('utf-8')).hexdigest()[:12]

    return {
        "ontol_model_attr": ontol_model_attr,
        "ontol_domain_attr": ontol_domain_attr,
        "ontol_feature_attr": ontol_feature_attr,
        "ontol_model": ontol_model,
        "ontol_domain_model": ontol_domain_model,
        "ontol_feature_model": ontol_feature_model,
        "_version": _version,
    }


# ═══════════════════════════════════════════════════════════════
# 领域模板 CRUD — ontol_domain_model 表
# ═══════════════════════════════════════════════════════════════

@router.get("/domain-models")
async def list_domain_models():
    """列出所有领域模板（扁平列表）。"""
    from business.domain_model.domain_service import list_domains as _list
    try:
        return _list()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/domain-models", status_code=201)
async def create_domain_model(request: Request):
    """创建领域模板。

    必填: name, code
    可选: domain_parent_id, domain_level, domain_description, domain_synonym, ontol_model_id
    """
    from business.domain_model.domain_service import create_domain as _create
    try:
        body = await request.json()
        rid = _create(body)
        return {"id": rid}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/domain-models/{domain_id}")
async def update_domain_model(domain_id: str, request: Request):
    """更新领域模板。"""
    from business.domain_model.domain_service import update_domain as _update
    try:
        body = await request.json()
        _update(domain_id, body)
        return {"updated": True, "id": domain_id}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/domain-models/{domain_id}/preset-fields/{field_code}")
async def update_domain_preset_field(domain_id: str, field_code: str, body: dict):
    """保存动态继承预设字段在当前领域资产上的默认值覆盖。"""
    from business.domain_model.domain_service import set_domain_preset_override as _set
    if "default" not in body:
        raise HTTPException(status_code=400, detail="default 为必填字段")
    try:
        _set(domain_id, field_code, str(body["default"] or ""))
        return {"updated": True, "id": domain_id, "code": field_code}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/domain-models/{domain_id}")
async def delete_domain_model(domain_id: str):
    """软删除领域模板。"""
    from business.domain_model.domain_service import delete_domain as _delete
    try:
        _delete(domain_id)
        return {"deleted": True, "id": domain_id}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ═══════════════════════════════════════════════════════════════
# 领域字段 CRUD — 走 ontol_domain_attr 专属表
# ═══════════════════════════════════════════════════════════════

@router.get("/domain-models/{domain_id}/attrs")
async def list_domain_attrs(domain_id: str):
    """获取指定领域模板的字段列表。"""
    from business.domain_model.domain_service import list_domain_fields as _list
    try:
        return _list(domain_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/domain-models/{domain_id}/attrs", status_code=201)
async def create_domain_attr(domain_id: str, body: dict):
    """创建领域字段（写入 ontol_domain_attr）。"""
    from business.domain_model.domain_service import create_domain_field as _create
    try:
        return _create(domain_id, body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/domain-models/{domain_id}/attrs/{attr_id}")
async def update_domain_attr(domain_id: str, attr_id: str, body: dict):
    """更新领域字段。"""
    from business.domain_model.domain_service import update_domain_field as _update
    try:
        return _update(attr_id, body, expected_domain_id=domain_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/domain-models/{domain_id}/attrs/{attr_id}")
async def delete_domain_attr(domain_id: str, attr_id: str):
    """删除领域字段。"""
    from business.domain_model.domain_service import delete_domain_field as _delete
    try:
        return _delete(attr_id, expected_domain_id=domain_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ═══════════════════════════════════════════════════════════════
# 特征本体模板 API（/feature-models/...）
# ═══════════════════════════════════════════════════════════════

@router.get("/feature-models/{feature_id}/inherited-fields")
async def get_feature_model_inherited_fields(feature_id: str):
    """获取特征本体模型的继承字段列表。"""
    from business.ontology.template_service import get_feature_fields as _get
    try:
        return _get(feature_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/feature-models/{feature_id}/nodes")
async def list_feature_attrs(feature_id: str):
    """查询特征本体节点列表。"""
    from business.domain_model.feature_model import list_feature_attrs as _list
    return _list(feature_id)


@router.post("/feature-models/{feature_id}/nodes", status_code=201)
async def create_feature_attr(feature_id: str, body: dict):
    """创建特征本体节点。"""
    from business.domain_model.feature_model import create_feature_attr as _create
    try:
        return _create(feature_id, body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="字段编码已存在")


@router.put("/feature-models/{feature_id}/nodes/{node_id}")
async def update_feature_attr_route(feature_id: str, node_id: str, body: dict):
    """更新特征本体节点。"""
    from business.domain_model.feature_model import update_feature_attr as _update
    try:
        return _update(node_id, body, expected_feature_id=feature_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="字段编码已存在")


@router.delete("/feature-models/{feature_id}/nodes/{node_id}")
async def delete_feature_attr_route(feature_id: str, node_id: str):
    """删除特征本体节点。"""
    from business.domain_model.feature_model import delete_feature_attr as _delete
    try:
        return _delete(node_id, expected_feature_id=feature_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


# ═══════════════════════════════════════════════════════════════
# 特征本体模板 CRUD — 走 ontol_feature_model 表
# ═══════════════════════════════════════════════════════════════

@router.get("/feature-models")
async def list_feature_models(domain_model_id: str = None):
    """列出所有特征本体模板（扁平列表）。

    Args:
        domain_model_id: 可选，按关联的领域模型 ID 过滤（ontol_domain_model_id 列）。
    """
    from business.domain_model.feature_model import list_all_features as _list
    try:
        # 有 domain_model_id → 只查该领域关联的特征主体；否则查全量
        where = {"ontol_domain_model_id": domain_model_id} if domain_model_id else None
        return _list(where=where)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/feature-models/stats")
async def feature_models_stats():
    """获取特征本体模板统计。"""
    from business.domain_model.feature_model import list_all_features as _list
    from business.domain_model.feature_model import list_feature_attrs as _list_attrs
    try:
        models = _list()
        model_count = len(models)
        node_count = 0
        for m in models:
            attrs = _list_attrs(m["id"])
            node_count += len(attrs)
        return {"model_count": model_count, "node_count": node_count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/feature-models/{feature_id}")
async def get_feature_model(feature_id: str, with_attrs: bool = False):
    """获取特征本体模板详情，可选带字段列表。"""
    from business.domain_model.feature_model import get_feature_with_fields, get_feature
    try:
        if with_attrs:
            m = get_feature_with_fields(feature_id)
            if m is None:
                raise HTTPException(status_code=404, detail="特征本体模板不存在")
            return m
        m = get_feature(feature_id)
        if m is None:
            raise HTTPException(status_code=404, detail="特征本体模板不存在")
        return m
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/feature-models", status_code=201)
async def create_feature_model(request: Request):
    """创建特征本体模板。

    必填: name, code
    可选: feature_parent_id, feature_level, feature_description, feature_synonym, ontol_model_id
    """
    from business.domain_model.feature_model import create_feature_with_fields
    try:
        body = await request.json()
        fields = body.pop("custom_fields", [])
        if not isinstance(fields, list):
            raise ValueError("自定义字段列表格式无效")
        rid = create_feature_with_fields(body, fields)
        return {"id": rid}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="本体或字段编码已存在")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/feature-models/{feature_id}/save")
async def save_feature_model_and_fields(feature_id: str, body: dict):
    from business.domain_model.feature_model import save_feature_with_fields

    try:
        save_feature_with_fields(feature_id, body.get("feature") or {}, body.get("fields") or [])
        return {"updated": True, "id": feature_id}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="本体或字段编码已存在")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/feature-models/{feature_id}")
async def update_feature_model(feature_id: str, request: Request):
    """更新特征本体模板。"""
    from business.domain_model.feature_model import update_feature as _update
    try:
        body = await request.json()
        _update(feature_id, body)
        return {"updated": True, "id": feature_id}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/feature-models/{feature_id}")
async def delete_feature_model(feature_id: str):
    """软删除特征本体模板。"""
    from business.domain_model.feature_model import delete_feature as _delete
    try:
        _delete(feature_id)
        return {"deleted": True, "id": feature_id}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ═══════════════════════════════════════════════════════════════
# 语义转换 API — 对应表 ontol_semantic_mapping / ontol_semantic_mapping_type / ontol_scene_semantic_relation
# ═══════════════════════════════════════════════════════════════

@router.get("/semantic-mapping-types")
async def list_semantic_mapping_types():
    """列出所有语义分类（ontol_semantic_mapping_type）。"""
    from business.domain_model.semantic_service import list_semantic_types as _list
    return _list()


@router.get("/semantic-mapping-types/{type_id}")
async def get_semantic_mapping_type(type_id: str):
    """获取单个语义分类详情。"""
    from business.domain_model.semantic_service import get_semantic_type as _get
    m = _get(type_id)
    if m is None:
        raise HTTPException(status_code=404, detail="语义分类不存在")
    return m


@router.post("/semantic-mapping-types", status_code=201)
async def create_semantic_mapping_type(body: dict):
    """创建语义分类。必填: name。"""
    from business.domain_model.semantic_service import create_semantic_type as _create
    try:
        rid = _create(body)
        return {"id": rid}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/semantic-mapping-types/{type_id}")
async def update_semantic_mapping_type(type_id: str, body: dict):
    """更新语义分类。"""
    from business.domain_model.semantic_service import update_semantic_type as _update
    try:
        _update(type_id, body)
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/semantic-mapping-types/{type_id}")
async def delete_semantic_mapping_type(type_id: str):
    """软删除语义分类。"""
    from business.domain_model.semantic_service import delete_semantic_type as _delete
    try:
        _delete(type_id)
        return {"deleted": True}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/semantic-mapping-types/export-excel")
async def export_semantic_types_excel():
    """导出语义分类为 Excel 模板。"""
    import tempfile
    from business.tool.excel_handler import write_excel, excel_response

    cols = [
        {"key": "action", "label": "操作"},
        {"key": "name", "label": "分类名称"},
        {"key": "code", "label": "编码"},
        {"key": "content", "label": "分类说明"},
    ]
    rows = [{c["key"]: "" for c in cols} for _ in range(5)]
    tmp = tempfile.mktemp(suffix=".xlsx")
    write_excel(tmp, "语义分类模板", cols, rows, validations=[
        {"col": 1, "options": ["新增", "修改", "删除"], "prompt": "请选择操作类型"},
    ])
    return excel_response(tmp, "语义分类模板.xlsx")


@router.post("/semantic-mapping-types/import-excel")
async def import_semantic_types_excel(file: UploadFile = File(...)):
    """上传 Excel 批量导入语义分类。"""
    import tempfile
    from business.tool.excel_handler import read_excel
    from business.domain_model.semantic_service import create_semantic_type as _create, update_semantic_type as _update, delete_semantic_type as _delete
    from business.tool.uuid_gen import new_id

    if not file.filename or not file.filename.endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="仅支持 .xlsx/.xls 文件")
    tmp = tempfile.mktemp(suffix=".xlsx")
    with open(tmp, "wb") as f:
        f.write(await file.read())
    try:
        headers, rows = read_excel(tmp)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Excel 解析失败: {e}")

    col_map = {"操作": "action", "分类名称": "name", "编码": "code", "分类说明": "content"}
    created, updated, deleted = 0, 0, 0
    for row in rows:
        data = {}
        for h in headers:
            k = col_map.get(h)
            if k and k != "action":
                data[k] = str(row.get(h, "") or "").strip()
        action = str(row.get("操作", "") or "").strip()
        if action == "新增":
            if data.get("name"):
                _create(data)
                created += 1
        elif action == "修改":
            # 按 code 匹配更新
            existing = _import_find_type_by_code(data.get("code", ""))
            if existing:
                _update(existing["id"], data)
                updated += 1
        elif action == "删除":
            existing = _import_find_type_by_code(data.get("code", ""))
            if existing:
                _delete(existing["id"])
                deleted += 1
    return {"ok": True, "created": created, "updated": updated, "deleted": deleted}


def _import_find_type_by_code(code: str) -> dict | None:
    """按 code 查语义分类（导入辅助）。"""
    from infrastructure.db.db_driver import get_driver
    if not code:
        return None
    return get_driver().fetchone_sync(
        "SELECT * FROM ontol_semantic_mapping_type WHERE code = ? AND delete_flag = '0'",
        (code,),
    )


@router.get("/semantic-mappings")
async def list_semantic_mappings(scene_id: str = "", dictionary_type_id: str = ""):
    """列出语义映射（可筛选 scene_id / dictionary_type_id）。"""
    from business.domain_model.semantic_service import list_semantic_mappings as _list
    return _list(
        scene_id=scene_id or None,
        dictionary_type_id=dictionary_type_id or None,
    )


@router.get("/semantic-mappings/{mapping_id}")
async def get_semantic_mapping(mapping_id: str):
    """获取单条语义映射详情。"""
    from business.domain_model.semantic_service import get_semantic_mapping as _get
    m = _get(mapping_id)
    if m is None:
        raise HTTPException(status_code=404, detail="语义映射不存在")
    return m


@router.post("/semantic-mappings", status_code=201)
async def create_semantic_mapping(body: dict):
    """创建语义映射。必填: scene_id, name。"""
    from business.domain_model.semantic_service import create_semantic_mapping as _create
    try:
        rid = _create(body)
        return {"id": rid}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/semantic-mappings/{mapping_id}")
async def update_semantic_mapping(mapping_id: str, body: dict):
    """更新语义映射。"""
    from business.domain_model.semantic_service import update_semantic_mapping as _update
    try:
        _update(mapping_id, body)
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/semantic-mappings/{mapping_id}")
async def delete_semantic_mapping(mapping_id: str):
    """软删除语义映射。"""
    from business.domain_model.semantic_service import delete_semantic_mapping as _delete
    try:
        _delete(mapping_id)
        return {"deleted": True}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/scene-semantic-relations")
async def list_scene_semantic_relations(scene_id: str = ""):
    """列出场景-语义关联（可按 scene_id 筛选）。"""
    from business.domain_model.semantic_service import list_semantic_relations as _list
    return _list(scene_id=scene_id or None)


@router.post("/scene-semantic-relations", status_code=201)
async def create_scene_semantic_relation(body: dict):
    """创建场景-语义关联。必填: scene_id。"""
    from business.domain_model.semantic_service import create_semantic_relation as _create
    try:
        rid = _create(body)
        return {"id": rid}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/scene-semantic-relations/{relation_id}")
async def update_scene_semantic_relation(relation_id: str, body: dict):
    """更新场景-语义关联。"""
    from business.domain_model.semantic_service import update_semantic_relation as _update
    try:
        _update(relation_id, body)
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/scene-semantic-relations/{relation_id}")
async def delete_scene_semantic_relation(relation_id: str):
    """软删除场景-语义关联。"""
    from business.domain_model.semantic_service import delete_semantic_relation as _delete
    try:
        _delete(relation_id)
        return {"deleted": True}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/ontology-models/{model_id}")
async def get_ontology_model(model_id: str, repo=Depends(get_ontology_repo)):
    """获取单个本体模型及其属性（含继承链）。"""
    try:
        if model_id != "tree":
            model = await repo.get_model_with_attrs(model_id)
        else:
            return await repo.get_full_tree_with_attrs()
        if model is None:
            model = await repo.model.get_by_id(model_id)
        return model
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database query failed: {e}")


@router.post("/ontology-models", status_code=201)
async def create_ontology_model(body: OntolModelCreateBody, repo=Depends(get_ontology_repo)):
    """创建本体模型（后端生成 UUID 主键，code 由用户指定并唯一校验）。"""
    from business.tool.uuid_gen import new_id
    from business.ontology import clear_cache, clear_domain_cache
    data = body.model_dump()
    data["id"] = new_id()  # 主键自动 UUID
    try:
        result = await repo.model.insert(data)
        clear_cache()
        clear_domain_cache()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Create failed: {e}")


@router.put("/ontology-models/{model_id}")
async def update_ontology_model(model_id: str, body: OntolModelUpdateBody, repo=Depends(get_ontology_repo)):
    """更新本体模型（自动识别 ontol_model / ontol_domain_model）。"""
    from business.ontology import clear_cache, clear_domain_cache
    try:
        data = body.model_dump(exclude_none=True)

        # [FEAT] 检测 domain_synonym / query_variant → 更新 ontol_domain_model 表
        if "domain_synonym" in data or "query_variant" in data:
            from infrastructure.db.db_driver import get_driver

            # 提取 domain 专属字段（可能不在 data 中）
            _synonym = data.pop("domain_synonym", None)
            _query_variant = data.pop("query_variant", None)
            _remap = {
                "ontol_parent_id": "domain_parent_id",
                "ontol_model_desc": "domain_description",
            }
            domain_data = {}
            for k, v in data.items():
                col = _remap.get(k, k)
                domain_data[col] = v
            if _synonym is not None:
                domain_data["domain_synonym"] = _synonym
            if _query_variant is not None:
                domain_data["query_variant"] = _query_variant

            sets = ", ".join(f"{k}=?" for k in domain_data)
            vals = list(domain_data.values()) + [model_id]
            get_driver().execute_sync(f"UPDATE ontol_domain_model SET {sets} WHERE id=?", tuple(vals))
            clear_domain_cache()
            clear_cache()
            return {"updated": True, "model_id": model_id, "table": "ontol_domain_model"}

        # [FEAT] 检测 feature_synonym → 更新 ontol_feature_model 表
        if "feature_synonym" in data:
            from infrastructure.db.db_driver import get_driver
            _synonym2 = data.pop("feature_synonym")
            _remap2 = {
                "ontol_parent_id": "feature_parent_id",
                "ontol_model_desc": "feature_description",
            }
            feature_data = {}
            for k, v in data.items():
                col = _remap2.get(k, k)
                feature_data[col] = v
            feature_data["feature_synonym"] = _synonym2

            sets2 = ", ".join(f"{k}=?" for k in feature_data)
            vals2 = list(feature_data.values()) + [model_id]
            get_driver().execute_sync(f"UPDATE ontol_feature_model SET {sets2} WHERE id=?", tuple(vals2))
            from business.ontology import clear_feature_cache
            clear_feature_cache()
            clear_cache()
            return {"updated": True, "model_id": model_id, "table": "ontol_feature_model"}

        result = await repo.model.update(model_id, data)
        clear_cache()
        clear_domain_cache()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update failed: {e}")


@router.delete("/ontology-models/{model_id}")
async def delete_ontology_model(model_id: str, soft: bool = True, repo=Depends(get_ontology_repo)):
    """删除本体模型（默认软删除）。"""
    from business.ontology import clear_cache, clear_domain_cache
    try:
        deleted = await repo.model.delete(model_id, soft=soft)
        clear_cache()
        clear_domain_cache()
        return {"deleted": True, "model_id": model_id, "soft": soft}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete failed: {e}")


@router.get("/ontology-models/{model_id}/attrs")
async def list_model_attrs(model_id: str, is_system: Optional[str] = None, repo=Depends(get_ontology_repo)):
    """获取模型属性列表。"""
    try:
        return await repo.get_attrs_by_model(model_id, is_system=is_system)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database query failed: {e}")


@router.post("/ontology-models/{model_id}/attrs", status_code=201)
async def create_model_attr(model_id: str, body: OntolModelAttrCreateBody, repo=Depends(get_ontology_repo)):
    """创建模型属性（后端生成 UUID 主键，前端传的 id 会被忽略）。"""
    from business.tool.uuid_gen import new_id
    from business.ontology import clear_cache, clear_domain_cache
    if not await repo.model.get_by_id(model_id):
        raise HTTPException(status_code=404, detail="本体模板不存在")
    data = body.model_dump(exclude_none=True)
    data["id"] = new_id()          # 用 UUID 覆盖前端传的 id
    data["ontol_model_id"] = model_id
    data.setdefault("create_time", DateUtils.now())
    data.setdefault("delete_flag", "0")
    if data["code"].startswith("ontoL_") or data.get("attr_is_system") == "1":
        raise HTTPException(status_code=400, detail="ontoL_ 前缀保留给系统预设字段")
    try:
        result = await repo.attr.insert(data)
        clear_cache()
        clear_domain_cache()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Create attr failed: {e}")


@router.put("/ontology-models/{model_id}/attrs/{attr_id}")
async def update_model_attr(model_id: str, attr_id: str, body: OntolModelAttrUpdateBody, repo=Depends(get_ontology_repo)):
    """更新模型属性。系统预设字段（attr_is_system='1'）不可修改。"""
    from business.ontology import clear_cache, clear_domain_cache
    try:
        existing = await repo.attr.get_by_id(attr_id)
        if not existing or existing.get("ontol_model_id") != model_id:
            raise HTTPException(status_code=404, detail="字段不属于当前本体模板")
        if existing and existing.get("code", "").startswith("ontoL_"):
            raise HTTPException(status_code=403, detail="系统预设字段不可修改")
        if body.code and body.code.startswith("ontoL_"):
            raise HTTPException(status_code=400, detail="ontoL_ 前缀保留给系统预设字段")
        result = await repo.attr.update(attr_id, body.model_dump(exclude_none=True))
        clear_cache()
        clear_domain_cache()
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update attr failed: {e}")


@router.delete("/ontology-models/{model_id}/attrs/{attr_id}")
async def delete_model_attr(model_id: str, attr_id: str, repo=Depends(get_ontology_repo)):
    """删除模型属性。系统预设字段（attr_is_system='1'）不可删除。"""
    try:
        # 检查是否为系统预设字段
        existing = await repo.attr.get_by_id(attr_id)
        if not existing or existing.get("ontol_model_id") != model_id:
            raise HTTPException(status_code=404, detail="字段不属于当前本体模板")
        if existing and existing.get("code", "").startswith("ontoL_"):
            raise HTTPException(status_code=403, detail="系统预设字段不可删除")
        await repo.attr.delete(attr_id)
        # [FIX] 清除缓存，确保下次查询不再返回已删除字段
        from business.ontology import clear_cache, clear_domain_cache
        clear_cache()
        clear_domain_cache()
        return {"deleted": True, "attr_id": attr_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete attr failed: {e}")


# =========================================================================
# Excel 批量导入/导出 — 业务逻辑在 business/upload/excel_service.py
# =========================================================================

_EXCEL_COLS = [
    {"key": "action",   "label": "操作",     "width": 10},
    {"key": "code",     "label": "字段编码",  "width": 18},
    {"key": "name",     "label": "字段名称",  "width": 16},
    {"key": "data_type","label": "数据类型",  "width": 12},
    {"key": "length",   "label": "长度",     "width": 8},
    {"key": "required", "label": "必填",      "width": 7},
    {"key": "is_only",  "label": "唯一",      "width": 7},
    {"key": "default",  "label": "默认值",    "width": 14},
    {"key": "desc",     "label": "描述",      "width": 24},
]


@router.get("/ontology-models/{model_id}/export-excel")
async def export_model_attrs_excel(model_id: str, attr_mapping: str = "00"):
    """导出模型字段为 Excel 模板。"""
    import tempfile
    from business.upload.excel_service import export_attrs
    from business.tool.excel_handler import write_excel, excel_response

    model_name, rows = export_attrs(model_id, attr_mapping)
    for _ in range(5):
        rows.append({c["key"]: "" for c in _EXCEL_COLS})
    tmp = tempfile.mktemp(suffix=".xlsx")
    write_excel(tmp, "字段模板", _EXCEL_COLS, rows, validations=[
        {"col": 1, "options": ["新增", "修改", "删除"], "prompt": "请选择操作类型"},
    ])
    return excel_response(tmp, f"{model_name}_{model_id}_字段模板.xlsx")


@router.post("/ontology-models/{model_id}/import-excel")
async def import_model_attrs_excel(
    model_id: str,
    file: UploadFile = File(...),
    attr_mapping: str = "00",
):
    """上传 Excel 批量处理字段 — 新增/修改/删除。"""
    import tempfile
    from business.tool.excel_handler import read_excel
    from business.upload.excel_service import import_attrs

    if not file.filename or not file.filename.endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="仅支持 .xlsx/.xls 文件")
    tmp = tempfile.mktemp(suffix=".xlsx")
    with open(tmp, "wb") as f:
        f.write(await file.read())
    try:
        headers, rows = read_excel(tmp)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Excel 解析失败: {e}")

    col_map = {"操作":"action","字段编码":"code","字段名称":"name","数据类型":"data_type",
               "长度":"length","必填":"required","唯一":"is_only","默认值":"default","描述":"desc"}
    normalized = []
    for row in rows:
        nr = {}
        for h, v in row.items():
            nr[col_map.get(h, h)] = v
        normalized.append(nr)

    from business.ontology import clear_cache, clear_domain_cache
    result = import_attrs(model_id, attr_mapping, normalized)
    clear_cache()
    clear_domain_cache()
    return result


# =========================================================================
# Upload & File Management
# =========================================================================
import os
import json as _json
from business.tool.dateUtils import DateUtils

_UPLOAD_HISTORY_FILE = _Path("infrastructure/storage/uploads/.history.json")


def _read_history() -> list:
    if _UPLOAD_HISTORY_FILE.exists():
        try:
            return _json.loads(_UPLOAD_HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def _write_history(entries: list):
    _UPLOAD_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    _UPLOAD_HISTORY_FILE.write_text(_json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")


def _append_history(entry: dict):
    entries = _read_history()
    entries.insert(0, entry)
    # keep last 200
    _write_history(entries[:200])


@router.get("/upload/history")
async def upload_history():
    """返回历史上传记录。"""
    return _read_history()


@router.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    """接收文件上传，保存到 infrastructure/storage/ 目录。"""
    from pathlib import Path as _PathLocal

    upload_dir = _PathLocal("infrastructure/storage/uploads")
    upload_dir.mkdir(parents=True, exist_ok=True)

    safe_name = os.path.basename(file.filename or "untitled")
    dest = upload_dir / safe_name

    try:
        content = await file.read()
        if len(content) > 50 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="File exceeds 50MB limit")

        dest.write_bytes(content)
        now_str = DateUtils.isoFormat()

        entry = {
            "filename": safe_name,
            "size": len(content),
            "path": str(dest),
            "uploaded_at": now_str,
            "uploaded": True,
        }
        _append_history(entry)

        return entry
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/upload/preview/{filename:path}")
async def preview_file(filename: str):
    """在线预览上传的文件。文本文件返回内容，二进制文件返回 download URL。"""
    from fastapi.responses import FileResponse, PlainTextResponse

    upload_dir = _Path("infrastructure/storage/uploads")
    safe_name = os.path.basename(filename)
    file_path = upload_dir / safe_name

    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"File '{safe_name}' not found")

    # 文本类直接返回内容
    text_exts = {".txt", ".json", ".csv", ".xml", ".rdf", ".owl", ".ttl", ".nt", ".swrl"}
    if file_path.suffix.lower() in text_exts:
        try:
            content = file_path.read_text(encoding="utf-8")
            return {"type": "text", "filename": safe_name, "content": content}
        except UnicodeDecodeError:
            pass

    return FileResponse(str(file_path), filename=safe_name)


@router.delete("/upload/{filename:path}")
async def delete_file(filename: str):
    """删除上传的文件（同时清理历史记录）。"""
    upload_dir = _Path("infrastructure/storage/uploads")
    safe_name = os.path.basename(filename)
    file_path = upload_dir / safe_name

    file_deleted = False
    if file_path.exists():
        try:
            file_path.unlink()
            file_deleted = True
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    # 无论文件是否存在，都从历史记录中移除该条目
    history = _read_history()
    remaining = [e for e in history if e.get("filename") != safe_name]
    if len(remaining) != len(history):
        _write_history(remaining)

    return {"deleted": True, "filename": safe_name, "file_on_disk": file_deleted}


# =========================================================================
# 本体类型感知的实体解析 & 图数据库导入
# =========================================================================

_ONTOLOGY_TREE_CACHE: Optional[list] = None   # 树形结构（含层级关系）


# ── 上传解析/导入路由 — 业务逻辑已迁移至 business/upload/ ──


class ParseTriplesRequest(BaseModel):
    filename: str = Field(..., description="要解析的文件名")
    model: str = Field("", description="使用的 LLM 模型名")


class ImportEntitiesRequest(BaseModel):
    filename: str = Field(..., description="来源文件名")
    entities: list[dict] = Field(..., description="本体实体列表")
    relationships: list[dict] = Field(default_factory=list, description="关系列表")
    scene_ids: list[str] = Field(default_factory=list, description="关联的场景ID列表")
    log_id: str = Field(default="", description="上传监管日志ID，用于逐条更新导入进度")


class ValidateEntitiesRequest(BaseModel):
    entities: list[dict] = Field(..., description="待校验的实体列表")
    model: str = Field(default="", description="LLM 配置 ID，空则用默认")


@router.post("/upload/validate-entities")
async def validate_entities_for_import(body: ValidateEntitiesRequest):
    """[FEAT] Step 3 — 属性填写：LLM 根据字段模板填写属性值。"""
    from business.upload.auto_import.step3_attributes import fill_entity_attributes as _fill
    return await _fill(body.entities, body.model)


@router.post("/upload/parse")
async def parse_file_to_entities(body: ParseTriplesRequest):
    """[FEAT] Step 1+3 — 本体分类 + 属性填写。"""
    from business.upload.auto_import.step1_classify import classify_ontology_elements
    from business.upload.validation import fill_entity_values
    import traceback, logging
    _logger = logging.getLogger(__name__)

    # Step 1: 分类
    try:
        result = await classify_ontology_elements(body.filename, body.model)
    except Exception as e:
        _logger.error(f"AI 解析失败: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"AI 解析失败: {e}")

    # 监管日志（不阻断主流程）
    entities = result.get("entities", [])
    rels = result.get("relationships", [])
    log_id = ""
    try:
        log_id = _write_upload_log(body.filename,
            entity_count=len(entities), relationship_count=len(rels),
            parse_model_id=body.model,
            chunks_total=result.get("chunks_total", 0),
            chunks_success=result.get("chunks_success", 0),
            chunks_failed=result.get("chunks_failed", 0),
            step_upload_status="ok", step_parse_status="ok",
            step_parse_msg=f"解析出 {len(entities)} 实体 · {len(rels)} 关系",
            current_step="parsed")
    except Exception:
        pass

    # Step 3: 属性填写
    if entities:
        try:
            fill_result = await fill_entity_values(entities, body.model)
            result["entities"] = fill_result.get("entities", entities)
            result["filled_count"] = fill_result.get("filled_count", 0)
            result["fill_log"] = fill_result.get("fill_log", [])
            result["fill_summary"] = fill_result.get("summary", "")
            if log_id:
                try:
                    _update_upload_log(log_id,
                        filled_count=fill_result.get("filled_count", 0),
                        step_fill_status="ok", current_step="filled")
                except Exception:
                    pass
        except Exception as e:
            _logger.warning(f"属性填写失败: {e}")
            result["filled_count"] = 0
            result["fill_log"] = []
            result["fill_summary"] = f"属性填写失败: {e}"

    result["log_id"] = log_id
    return result


@router.post("/upload/import-entities")
async def import_entities_to_neo4j(body: ImportEntitiesRequest):
    """导入实体和关系到图数据库。若带 log_id 则逐条更新导入进度。"""
    from business.upload.import_service import import_entities_to_graph
    import traceback, logging, time
    _logger = logging.getLogger(__name__)

    log_id = body.log_id
    if log_id:
        _step_upload_log(log_id, "import", "running", msg="正在导入图数据库...")

    t0 = time.time()
    try:
        result = await import_entities_to_graph(
            body.entities, body.relationships, body.filename, log_id=log_id,
        )
    except Exception as e:
        _logger.error(f"实体导入失败: {e}\n{traceback.format_exc()}")
        if log_id:
            _step_upload_log(log_id, "import", "failed", msg=str(e)[:500])
        raise HTTPException(status_code=500, detail=f"导入失败: {e}")

    t_ms = int((time.time() - t0) * 1000)
    if log_id:
        _step_upload_log(log_id, "import", "ok", duration_ms=t_ms,
            msg=f"节点 {result.get('nodes_created', 0)} 个 · 边 {result.get('edges_created', 0)} 条")
        _update_upload_log(log_id,
            nodes_created=result.get("nodes_created", 0),
            edges_created=result.get("edges_created", 0),
            current_step="imported")

    return result


# 保留旧的 import-triples 兼容接口
class ImportTriplesRequest(BaseModel):
    filename: str = Field(..., description="来源文件名")
    triples: list[dict] = Field(..., description="三元组列表")


@router.post("/upload/import-triples")
async def import_triples_to_neo4j(body: ImportTriplesRequest):
    """兼容旧接口: 将三元组导入图数据库。新代码请使用 /upload/import-entities。"""
    return await import_entities_to_neo4j(
        ImportEntitiesRequest(
            filename=body.filename,
            entities=[
                {"name": t.get("subject", ""), "ont_type": "M_ENTITY", "properties": {"name": t.get("subject", "")}}
                for t in body.triples
            ]
            + [
                {"name": t.get("object", ""), "ont_type": "M_ENTITY", "properties": {"name": t.get("object", "")}}
                for t in body.triples
            ],
            relationships=body.triples,
        )
    )


# [FEAT] Agentic 本体构建 — 五步一体化端点
class AutoImportRequest(BaseModel):
    filename: str = Field(..., description="要解析和导入的文件名")
    model: str = Field(default="", description="LLM 配置 ID，空则用默认")
    scene_ids: list[str] = Field(default_factory=list, description="关联的场景ID列表")
    copy_version: str = Field(default="", description="推理副本版本号（空则自动生成 文件名_时间戳）")
    confidence_threshold: float = Field(default=0.5, ge=0, le=1.0, description="推理置信度阈值（0=不校验）")
    rules: list[str] = Field(default_factory=list, description="启用的推理规则名称列表，空=全部启用")


@router.post("/upload/auto-import")
async def auto_import_stream(body: AutoImportRequest):
    """[FEAT] Agentic本体构建 — SSE 流式 (分类→模板+查重→属性填写→关系拼接→审查入库)。"""
    from business.upload.auto_import.pipeline import agentic_import_pipeline_sse

    async def _gen():
        async for event in agentic_import_pipeline_sse(
            filename=body.filename,
            model=body.model,
            scene_ids=body.scene_ids,
            copy_version=body.copy_version,
            confidence_threshold=body.confidence_threshold,
            rules=body.rules or None,
        ):
            import json as _json
            yield f"data: {_json.dumps(event, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(
        _gen(), media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


@router.post("/upload/auto-import-batch")
async def auto_import_batch(body: AutoImportRequest):
    """[FEAT] Agentic本体构建 — Batch 模式 (非流式, 返回完整 JSON)。"""
    from business.upload.auto_import.pipeline import agentic_import_pipeline
    return await agentic_import_pipeline(
        filename=body.filename,
        model=body.model,
        scene_ids=body.scene_ids,
        copy_version=body.copy_version,
        confidence_threshold=body.confidence_threshold,
        rules=body.rules or None,
    )


# =========================================================================
# 上传日志 CRUD + 流程监管 (ontol_upload_log)
# =========================================================================

def _write_upload_log(filename: str, **kwargs) -> str:
    """创建上传日志记录，返回 log_id。"""
    from business.tool.uuid_gen import new_id
    from infrastructure.db.db_driver import get_driver
    log_id = new_id()
    cols = ["id", "filename"]
    vals = [log_id, filename]
    for k, v in kwargs.items():
        cols.append(k)
        vals.append(v)
    placeholders = ", ".join("?" for _ in vals)
    get_driver().execute_sync(
        f"INSERT INTO ontol_upload_log ({', '.join(cols)}) VALUES ({placeholders})",
        tuple(vals),
    )
    return log_id


def _step_upload_log(log_id: str, step: str, status: str, duration_ms: int = 0, msg: str = ""):
    """更新单步状态 + 切换 current_step。"""
    from infrastructure.db.db_driver import get_driver
    get_driver().execute_sync(
        f"UPDATE ontol_upload_log SET step_{step}_status=?, step_{step}_duration_ms=?, step_{step}_msg=?, current_step=?, update_time=datetime('now') WHERE id=?",
        (status, duration_ms, msg, f"{step}_{status}" if status == "ok" else step, log_id),
    )


def _update_upload_log(log_id: str, **kwargs):
    """更新上传日志任意字段。"""
    if not kwargs:
        return
    from infrastructure.db.db_driver import get_driver
    sets = ", ".join(f"{k}=?" for k in kwargs)
    vals = list(kwargs.values()) + [log_id]
    get_driver().execute_sync(
        f"UPDATE ontol_upload_log SET {sets}, update_time=datetime('now') WHERE id=?", tuple(vals)
    )


@router.get("/upload-logs")
async def list_upload_logs(keyword: str = "", limit: int = 50, offset: int = 0):
    """查询上传日志列表（监管列表）。"""
    import asyncio
    from infrastructure.db.db_driver import get_driver
    def _query():
        cond = ["delete_flag='0'"]; params = []
        if keyword:
            cond.append("filename LIKE ?"); params.append(f"%{keyword}%")
        w = " AND ".join(cond)
        rows = get_driver().fetchall_sync(
            f"SELECT * FROM ontol_upload_log WHERE {w} ORDER BY create_time DESC LIMIT ? OFFSET ?",
            tuple(params) + (limit, offset),
        )
        total = get_driver().fetchall_sync(f"SELECT count(*) AS cnt FROM ontol_upload_log WHERE {w}", tuple(params))[0]["cnt"]
        return rows, total
    rows, total = await asyncio.to_thread(_query)
    return {"rows": rows, "total": total}


@router.get("/upload-logs/{log_id}")
async def get_upload_log(log_id: str):
    """获取单条上传日志完整监管详情。"""
    import asyncio
    from infrastructure.db.db_driver import get_driver
    row = await asyncio.to_thread(
        get_driver().fetchone_sync,
        "SELECT * FROM ontol_upload_log WHERE id=? AND delete_flag='0'", (log_id,),
    )
    if not row: raise HTTPException(status_code=404, detail="日志不存在")
    return row


@router.delete("/upload-logs/{log_id}")
async def delete_upload_log(log_id: str):
    """软删除上传日志。"""
    import asyncio
    from infrastructure.db.db_driver import get_driver
    await asyncio.to_thread(get_driver().execute_sync,
        "UPDATE ontol_upload_log SET delete_flag='1' WHERE id=?", (log_id,))
    return {"ok": True}


# =========================================================================
# 场景管理 CRUD (ontol_model_scene)
# =========================================================================

class SceneCreate(BaseModel):
    id: str = Field(default="", max_length=32, description="场景ID，留空自动生成UUID")
    name: str = Field(..., max_length=100, description="场景名称")
    code: Optional[str] = Field(None, max_length=50, description="场景编码（唯一）")
    scene_desc: Optional[str] = Field(None, max_length=500, description="场景描述")
    parent_scene_id: Optional[str] = Field(None, max_length=32, description="父场景ID")
    create_user: Optional[str] = Field(None, max_length=32, description="创建人ID")

class SceneUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100, description="场景名称")
    code: Optional[str] = Field(None, max_length=50, description="场景编码")
    scene_desc: Optional[str] = Field(None, max_length=500, description="场景描述")
    parent_scene_id: Optional[str] = Field(None, max_length=32, description="父场景ID")
    delete_flag: Optional[str] = Field(None, max_length=2, description="删除标志")
    enabled: Optional[bool] = Field(None, description="场景是否启动")


class SceneRuntimeConfigUpdate(BaseModel):
    enabled: bool = Field(..., description="场景是否启动")
    node_ids: list[str] = Field(default_factory=list, description="允许参与推理的图节点 snowflake_id")
    rule_names: list[str] = Field(default_factory=list, description="场景专属推理规则名称")


async def _query_scene(sql: str, params: tuple = ()) -> list[dict]:
    """执行场景表查询。"""
    import asyncio
    from infrastructure.db.db_driver import get_driver
    return await asyncio.to_thread(get_driver().fetchall_sync, sql, params)


async def _execute_scene(sql: str, params: tuple = ()) -> None:
    """执行场景表写操作。"""
    import asyncio
    from infrastructure.db.db_driver import get_driver
    await asyncio.to_thread(get_driver().execute_sync, sql, params)


@router.get("/scenes")
async def list_scenes(request: Request, keyword: Optional[str] = None, category_id: Optional[str] = None,
                      page: int = Query(default=1, ge=1), page_size: Optional[int] = Query(default=None, ge=1, le=200)):
    """列出所有场景（含已选实体数 entity_count），支持关键词搜索。"""
    import asyncio
    from infrastructure.db.scene_repo import list_scenes as _list_scenes, list_scenes_page
    await _scene_actor(request, "scene:view")
    try:
        if page_size is not None:
            return await asyncio.to_thread(list_scenes_page, keyword or "", category_id or "", page, page_size)
        return await asyncio.to_thread(_list_scenes, keyword or "", category_id or "")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Scene query failed: {e}")


class SceneCategoryPayload(BaseModel):
    model_config = {"extra": "forbid"}

    name: str = Field(..., max_length=100)
    code: str = Field(default="", max_length=50)
    parent_id: str = Field(default="", max_length=32)
    category_desc: str = Field(default="", max_length=500)
    sort_order: int = Field(default=0, ge=0)


class SceneCategoryAssignmentPayload(BaseModel):
    model_config = {"extra": "forbid"}

    category_ids: list[str] = Field(default_factory=list, max_length=100)


@router.get("/scene-categories/tree")
async def list_scene_categories(request: Request):
    """列出场景分类树数据及每个分类的已分配场景数。"""
    from business.scene_category import list_category_tree
    await _scene_actor(request, "scene:view")
    return await asyncio.to_thread(list_category_tree)


@router.post("/scene-categories", status_code=201)
async def create_scene_category(request: Request, body: SceneCategoryPayload):
    from business.scene_category import create_category
    await _scene_actor(request, "scene:edit")
    try:
        return await asyncio.to_thread(create_category, body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/scene-categories/{category_id}")
async def update_scene_category(category_id: str, request: Request, body: SceneCategoryPayload):
    from business.scene_category import update_category
    await _scene_actor(request, "scene:edit")
    try:
        return await asyncio.to_thread(update_category, category_id, body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/scene-categories/{category_id}")
async def delete_scene_category(category_id: str, request: Request):
    from business.scene_category import delete_category
    await _scene_actor(request, "scene:edit")
    try:
        await asyncio.to_thread(delete_category, category_id)
        return {"deleted": True, "category_id": category_id}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/scenes/{scene_id}/categories")
async def get_scene_categories(scene_id: str, request: Request):
    """读取一个场景的分类分配。"""
    from business.scene_category import get_scene_category_ids
    await _scene_actor(request, "scene:view")
    try:
        category_ids = await asyncio.to_thread(get_scene_category_ids, scene_id)
        return {"scene_id": scene_id, "category_ids": category_ids}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/scenes/{scene_id}/categories")
async def replace_scene_category_assignments(scene_id: str, request: Request, body: SceneCategoryAssignmentPayload):
    """原子替换一个场景的分类分配。"""
    from business.scene_category import replace_scene_categories
    await _scene_actor(request, "scene:edit")
    try:
        category_ids = await asyncio.to_thread(
            replace_scene_categories, scene_id, body.category_ids
        )
        return {"scene_id": scene_id, "category_ids": category_ids}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/scenes/{scene_id}")
async def get_scene(scene_id: str):
    """获取单个场景详情。"""
    try:
        rows = await _query_scene(
            "SELECT * FROM ontol_model_scene WHERE id=? AND delete_flag='0'",
            (scene_id,),
        )
        if not rows:
            raise HTTPException(status_code=404, detail=f"Scene '{scene_id}' not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Scene query failed: {e}")


@router.post("/scenes", status_code=201)
async def create_scene(body: SceneCreate):
    """创建场景。id 留空时自动生成 UUID。"""
    from business.tool.uuid_gen import new_id
    try:
        scene_id = body.id.strip() if body.id else new_id()
        existing = await _query_scene(
            "SELECT id FROM ontol_model_scene WHERE id=? AND delete_flag='0'",
            (scene_id,),
        )
        if existing:
            raise HTTPException(status_code=409, detail=f"Scene ID '{scene_id}' already exists")

        # 检查 code 唯一性
        if body.code:
            dup = await _query_scene(
                "SELECT id FROM ontol_model_scene WHERE code=? AND delete_flag='0'",
                (body.code,),
            )
            if dup:
                raise HTTPException(status_code=409, detail=f"场景编码 '{body.code}' 已被使用")

        await _execute_scene(
            "INSERT INTO ontol_model_scene (id, name, code, scene_desc, parent_scene_id, create_user) VALUES (?,?,?,?,?,?)",
            (scene_id, body.name, body.code or None, body.scene_desc or "", body.parent_scene_id or None, body.create_user or ""),
        )
        try:
            from business.scene_chat_test import ensure_scene_test_page
            await __import__("asyncio").to_thread(ensure_scene_test_page, scene_id)
        except Exception:
            # 测试页与新场景必须成对出现，脚手架失败时仅回滚本次新插入记录。
            await _execute_scene("DELETE FROM ontol_model_scene WHERE id=?", (scene_id,))
            raise
        return await get_scene(scene_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Scene create failed: {e}")


@router.put("/scenes/{scene_id}")
async def update_scene(scene_id: str, body: SceneUpdate):
    """更新场景。系统预设场景（scene_is_system='1'）不可修改。"""
    try:
        rows = await _query_scene(
            "SELECT id, scene_is_system FROM ontol_model_scene WHERE id=? AND delete_flag='0'",
            (scene_id,),
        )
        if not rows:
            raise HTTPException(status_code=404, detail=f"Scene '{scene_id}' not found")
        if rows[0].get("scene_is_system") == "1":
            raise HTTPException(status_code=403, detail="系统预设场景不可修改")

        # 构建动态 UPDATE
        sets, params = [], []
        if body.name is not None:
            sets.append("name=?")
            params.append(body.name)
        if body.scene_desc is not None:
            sets.append("scene_desc=?")
            params.append(body.scene_desc)
        if body.code is not None:
            if body.code:
                dup = await _query_scene(
                    "SELECT id FROM ontol_model_scene WHERE code=? AND delete_flag='0' AND id!=?",
                    (body.code, scene_id),
                )
                if dup:
                    raise HTTPException(status_code=409, detail=f"场景编码 '{body.code}' 已被使用")
            sets.append("code=?")
            params.append(body.code)
        if body.parent_scene_id is not None:
            sets.append("parent_scene_id=?")
            params.append(body.parent_scene_id if body.parent_scene_id else None)
        if body.delete_flag is not None:
            sets.append("delete_flag=?")
            params.append(body.delete_flag)
        if body.enabled is not None:
            sets.append("enabled=?")
            params.append("1" if body.enabled else "0")
        if not sets:
            return await get_scene(scene_id)

        params.append(scene_id)
        await _execute_scene(
            f"UPDATE ontol_model_scene SET {', '.join(sets)} WHERE id=?",
            tuple(params),
        )
        return await get_scene(scene_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Scene update failed: {e}")


@router.get("/scenes/{scene_id}/runtime-config")
async def get_scene_runtime_config(scene_id: str):
    """获取场景的启动状态、固定图节点和场景专属推理规则。"""
    try:
        from business.scene_runtime import get_scene_runtime_config as get_config
        config = await __import__("asyncio").to_thread(get_config, scene_id)
        return {
            "scene_id": scene_id,
            "enabled": config["enabled"],
            "node_ids": sorted(config["node_ids"]),
            "rule_names": config["rules"],
        }
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Scene runtime config query failed: {exc}")


@router.put("/scenes/{scene_id}/runtime-config")
async def update_scene_runtime_config(scene_id: str, body: SceneRuntimeConfigUpdate):
    """原子替换场景的节点范围、规则集和启动状态。"""
    from business.tool.uuid_gen import new_id
    try:
        exists = await _query_scene(
            "SELECT id FROM ontol_model_scene WHERE id=? AND delete_flag='0'", (scene_id,)
        )
        if not exists:
            raise HTTPException(status_code=404, detail="场景不存在或已删除")
        await _execute_scene("UPDATE ontol_model_scene SET enabled=? WHERE id=?", ("1" if body.enabled else "0", scene_id))
        await _execute_scene("DELETE FROM ontol_scene_node WHERE scene_id=?", (scene_id,))
        await _execute_scene("DELETE FROM ontol_scene_reasoning_rule WHERE scene_id=?", (scene_id,))
        for node_id in dict.fromkeys(str(value) for value in body.node_ids if str(value).strip()):
            await _execute_scene(
                "INSERT INTO ontol_scene_node (id, scene_id, node_id) VALUES (?,?,?)",
                (new_id(), scene_id, node_id),
            )
        for rule_name in dict.fromkeys(value.strip() for value in body.rule_names if value.strip()):
            await _execute_scene(
                "INSERT INTO ontol_scene_reasoning_rule (id, scene_id, rule_name) VALUES (?,?,?)",
                (new_id(), scene_id, rule_name),
            )
        return await get_scene_runtime_config(scene_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Scene runtime config update failed: {exc}")


# =========================================================================
# 场景实体选择（创建本体场景第 1 步）
# 域=ontol_domain_model 顶级，类=域下子级模板，实体=该类对应的图实例
# =========================================================================

class SceneEntitySelectionUpdate(BaseModel):
    entity_ids: list[str] = Field(default_factory=list, description="已选实体（图节点 snowflake_id）列表")


@router.get("/scene-catalog/tree")
async def get_scene_catalog_tree(graph=Depends(get_graph)):
    """场景实体目录：域 → 类 两层 + 每类实例数（实体清单按类懒加载）。"""
    from business.scene_catalog import build_scene_catalog
    try:
        return await build_scene_catalog(graph)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Scene catalog query failed: {e}")


@router.get("/scene-catalog/entities")
async def get_scene_catalog_entities(class_id: str, keyword: str = "", graph=Depends(get_graph)):
    """按类列出实体清单，支持实体的名称模糊检索。"""
    from business.scene_catalog import list_class_entities
    try:
        return await list_class_entities(graph, class_id, keyword=keyword)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Scene entity list failed: {e}")


@router.get("/scenes/{scene_id}/entities")
async def get_scene_entities(scene_id: str, graph=Depends(get_graph)):
    """读取场景已选实体；附带实体展示信息，供从第 2 步返回第 1 步时恢复清单。"""
    from business.scene_catalog import get_scene_entities as _get, resolve_entities
    try:
        selection = await __import__("asyncio").to_thread(_get, scene_id)
        selection["entities"] = await resolve_entities(graph, selection["entity_ids"])
        return selection
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Scene entity query failed: {e}")


@router.put("/scenes/{scene_id}/entities")
async def update_scene_entities(
    scene_id: str, body: SceneEntitySelectionUpdate, graph=Depends(get_graph),
):
    """原子替换场景已选实体集合。"""
    from business.scene_catalog import replace_scene_entities
    try:
        return await replace_scene_entities(scene_id, body.entity_ids, graph)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Scene entity update failed: {e}")


@router.delete("/scenes/{scene_id}")
async def delete_scene(scene_id: str, request: Request, soft: bool = True):
    """删除场景（默认软删除）。系统预设场景（scene_is_system='1'）不可删除。"""
    await _scene_actor(request, "scene:delete")
    try:
        # 检查是否为系统预设
        rows = await _query_scene(
            "SELECT scene_is_system FROM ontol_model_scene WHERE id=? AND delete_flag='0'",
            (scene_id,),
        )
        if not rows:
            raise HTTPException(status_code=404, detail="场景不存在或已删除")
        if rows and rows[0].get("scene_is_system") == "1":
            raise HTTPException(status_code=403, detail="系统预设场景不可删除")
        if soft:
            from business.scene_category import soft_delete_scene_with_categories
            await asyncio.to_thread(soft_delete_scene_with_categories, scene_id)
        else:
            from business.scene_category import hard_delete_scene_with_categories
            await asyncio.to_thread(hard_delete_scene_with_categories, scene_id)
        return {"deleted": True, "scene_id": scene_id, "soft": soft}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Scene delete failed: {e}")


# =========================================================================
# 对话主表 CRUD (ontol_char) — [FEAT] 对话元数据存 DB，消息内容仍存浏览器 localStorage
# 业务逻辑集中在 business/chat/chat_service.py，路由只做参数校验 + 调用 + 响应
# =========================================================================

class ChatCreate(BaseModel):
    id: str = Field(..., description="对话UUID (chat_id)")
    name: str = Field(default="新对话", description="对话名称")
    code: Optional[str] = Field(default="", description="编码")


class ChatUpdate(BaseModel):
    name: Optional[str] = Field(None, description="对话名称")


@router.post("/chats")
async def create_chat(body: ChatCreate):
    """创建对话记录。"""
    try:
        from business.chat import chat_service
        rid = chat_service.create_chat(body.id, body.name, body.code or "")
        return {"id": rid, "name": body.name}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Create chat failed: {e}")


@router.get("/chats")
async def list_chats():
    """查询对话列表（按更新时间降序）。"""
    try:
        from business.chat import chat_service
        return chat_service.list_chats()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"List chats failed: {e}")


@router.put("/chats/{chat_id}")
async def update_chat(chat_id: str, body: ChatUpdate):
    """更新对话名称。"""
    try:
        from business.chat import chat_service
        ok = chat_service.update_chat(chat_id, body.name)
        if not ok:
            raise HTTPException(status_code=404, detail="Chat not found")
        return {"updated": True, "id": chat_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update chat failed: {e}")


@router.get("/chats/{chat_id}")
async def get_chat(chat_id: str):
    """获取单条对话记录。"""
    try:
        from business.chat import chat_service
        row = chat_service.get_chat(chat_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Chat not found")
        return row
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Get chat failed: {e}")


@router.delete("/chats/{chat_id}")
async def delete_chat(chat_id: str):
    """软删除对话记录。"""
    try:
        from business.chat import chat_service
        chat_service.delete_chat(chat_id)
        return {"deleted": True, "id": chat_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete chat failed: {e}")


# =========================================================================
# 对话-场景关系 CRUD (ontol_char_scene_relation)
# =========================================================================

class ChatSceneBind(BaseModel):
    chat_id: str = Field(..., description="对话UUID")
    scene_ids: list[str] = Field(..., description="场景ID列表")


@router.post("/chat-scenes/bind")
async def bind_chat_scenes(body: ChatSceneBind):
    """将对话绑定到多个场景（先删旧绑定，再批量插入）。"""
    try:
        # 先清理旧绑定
        await _execute_scene(
            "UPDATE ontol_char_scene_relation SET delete_flag='1' WHERE chat_id=?",
            (body.chat_id,),
        )
        # 批量插入新绑定
        from business.tool.uuid_gen import new_id
        for sid in body.scene_ids:
            rid = new_id()
            await _execute_scene(
                "INSERT INTO ontol_char_scene_relation (id, chat_id, scene_id) VALUES (?,?,?)",
                (rid, body.chat_id, sid),
            )
        return await get_chat_scenes(body.chat_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Bind chat scenes failed: {e}")


@router.get("/chat-scenes/{chat_id}")
async def get_chat_scenes(chat_id: str):
    """获取对话绑定的场景列表（带场景名称）。"""
    try:
        rows = await _query_scene(
            """SELECT r.id, r.scene_id, s.name, s.scene_desc
               FROM ontol_char_scene_relation r
               LEFT JOIN ontol_model_scene s ON r.scene_id = s.id
               WHERE r.chat_id=? AND r.delete_flag='0'
               ORDER BY r.create_time""",
            (chat_id,),
        )
        return rows
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query chat scenes failed: {e}")


@router.delete("/chat-scenes/{relation_id}")
async def unbind_chat_scene(relation_id: str):
    """删除对话-场景绑定（软删除）。"""
    try:
        await _execute_scene(
            "UPDATE ontol_char_scene_relation SET delete_flag='1' WHERE id=?",
            (relation_id,),
        )
        return {"deleted": True, "relation_id": relation_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unbind chat scene failed: {e}")


# =========================================================================
# 提示词管理 CRUD (ontol_scene_prompt)
# =========================================================================

class ScenePromptCreate(BaseModel):
    id: str = Field(..., max_length=32, description="提示词ID（主键）")
    scene_id: str = Field(..., max_length=32, description="所属场景ID")
    name: str = Field(..., max_length=100, description="提示词名称")
    prompt_content: str = Field(default="", description="提示词文本内容")
    prompt_desc: Optional[str] = Field(None, max_length=500, description="提示词描述")
    prompt_description: Optional[str] = Field(None, max_length=500, description="提示词调用时机说明")
    create_user: Optional[str] = Field(None, max_length=32, description="创建人ID")

class ScenePromptUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    prompt_content: Optional[str] = None
    prompt_desc: Optional[str] = Field(None, max_length=500)
    prompt_description: Optional[str] = Field(None, max_length=500)
    delete_flag: Optional[str] = Field(None, max_length=2)


@router.get("/scenes/{scene_id}/prompts")
async def list_scene_prompts(scene_id: str):
    """列出场景下的所有提示词。"""
    try:
        rows = await _query_scene(
            "SELECT * FROM ontol_scene_prompt WHERE scene_id=? AND delete_flag='0' ORDER BY create_time DESC",
            (scene_id,),
        )
        return rows
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query prompts failed: {e}")


@router.get("/prompts/{prompt_id}")
async def get_prompt(prompt_id: str):
    """获取单个提示词详情。"""
    try:
        rows = await _query_scene(
            "SELECT * FROM ontol_scene_prompt WHERE id=? AND delete_flag='0'",
            (prompt_id,),
        )
        if not rows:
            raise HTTPException(status_code=404, detail=f"Prompt {prompt_id} not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query prompt failed: {e}")


@router.post("/scenes/{scene_id}/prompts", status_code=201)
async def create_prompt(scene_id: str, body: ScenePromptCreate):
    """创建提示词。后端生成 UUID 主键。"""
    from business.tool.uuid_gen import new_id
    try:
        prompt_id = body.id if body.id else new_id()
        existing = await _query_scene("SELECT id FROM ontol_scene_prompt WHERE id=?", (prompt_id,))
        if existing:
            raise HTTPException(status_code=409, detail=f"Prompt ID '{prompt_id}' already exists")
        await _execute_scene(
            "INSERT INTO ontol_scene_prompt (id, scene_id, name, prompt_content, prompt_desc, prompt_description, create_user) VALUES (?,?,?,?,?,?,?)",
            (prompt_id, scene_id, body.name, body.prompt_content or "", body.prompt_desc or "", body.prompt_description or "", body.create_user or ""),
        )
        rows = await _query_scene("SELECT * FROM ontol_scene_prompt WHERE id=?", (prompt_id,))
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Create prompt failed: {e}")


@router.put("/prompts/{prompt_id}")
async def update_prompt(prompt_id: str, body: ScenePromptUpdate):
    """更新提示词。"""
    try:
        existing = await _query_scene("SELECT id FROM ontol_scene_prompt WHERE id=? AND delete_flag='0'", (prompt_id,))
        if not existing:
            raise HTTPException(status_code=404, detail=f"Prompt {prompt_id} not found")
        data = body.model_dump(exclude_none=True)
        if data:
            set_clause = ", ".join(f"{k}=?" for k in data)
            values = list(data.values()) + [prompt_id]
            await _execute_scene(f"UPDATE ontol_scene_prompt SET {set_clause} WHERE id=?", tuple(values))
        rows = await _query_scene("SELECT * FROM ontol_scene_prompt WHERE id=?", (prompt_id,))
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update prompt failed: {e}")


@router.delete("/prompts/{prompt_id}")
async def delete_prompt(prompt_id: str, soft: bool = True):
    """删除提示词（默认软删除）。"""
    try:
        if soft:
            await _execute_scene("UPDATE ontol_scene_prompt SET delete_flag='1' WHERE id=?", (prompt_id,))
        else:
            await _execute_scene("DELETE FROM ontol_scene_prompt WHERE id=?", (prompt_id,))
        return {"deleted": True, "prompt_id": prompt_id, "soft": soft}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete prompt failed: {e}")


# =========================================================================
# 词典 CRUD (ontol_scene_dictionary)
# =========================================================================

class DictCreate(BaseModel):
    id: str = Field(default="", max_length=32, description="词典ID，留空自动生成UUID")
    scene_id: str = Field(..., max_length=32, description="所属场景ID")
    name: str = Field(..., max_length=200, description="词典名称")
    code: str = Field(..., max_length=100, description="词典编码（必填唯一）")
    dictionary_type_id: Optional[str] = Field(None, max_length=32, description="词条分类ID")
    dictionary_content: Optional[str] = Field(None, description="词典内容")
    translation: Optional[str] = Field(None, description="翻译（不同场景下的翻译映射）")

class DictUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    code: Optional[str] = Field(None, max_length=100)
    dictionary_type_id: Optional[str] = Field(None, max_length=32)
    dictionary_content: Optional[str] = None
    translation: Optional[str] = None
    delete_flag: Optional[str] = Field(None, max_length=2)


@router.get("/scenes/{scene_id}/dictionaries")
async def list_scene_dicts(scene_id: str):
    """列出场景下的所有词典，连带词条分类名。"""
    try:
        rows = await _query_scene(
            """SELECT d.*, dt.name
               FROM ontol_scene_dictionary d
               LEFT JOIN ontol_dictionary_type dt ON d.dictionary_type_id = dt.id
               WHERE d.scene_id=? AND d.delete_flag='0'
               ORDER BY d.create_time DESC""",
            (scene_id,),
        )
        return rows
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query dictionaries failed: {e}")


@router.get("/dictionaries")
async def list_all_dicts(dictionary_type_id: str = ""):
    """列出所有词典（可选的按词条分类筛选），带场景名和分类名。"""
    try:
        if dictionary_type_id:
            rows = await _query_scene(
                """SELECT d.*, s.name, dt.name
                   FROM ontol_scene_dictionary d
                   LEFT JOIN ontol_model_scene s ON d.scene_id = s.id
                   LEFT JOIN ontol_dictionary_type dt ON d.dictionary_type_id = dt.id
                   WHERE d.delete_flag='0' AND d.dictionary_type_id=?
                   ORDER BY d.create_time DESC""",
                (dictionary_type_id,),
            )
        else:
            rows = await _query_scene(
                """SELECT d.*, s.name, dt.name
                   FROM ontol_scene_dictionary d
                   LEFT JOIN ontol_model_scene s ON d.scene_id = s.id
                   LEFT JOIN ontol_dictionary_type dt ON d.dictionary_type_id = dt.id
                   WHERE d.delete_flag='0'
                   ORDER BY d.create_time DESC"""
            )
        return rows
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query dictionaries failed: {e}")


@router.post("/dictionaries", status_code=201)
async def create_dict_direct(body: DictCreate):
    """创建词典（直发接口，scene_id 从 body 传入）。"""
    from business.tool.uuid_gen import new_id
    try:
        dict_id = body.id.strip() if body.id else new_id()
        existing = await _query_scene("SELECT id FROM ontol_scene_dictionary WHERE id=?", (dict_id,))
        if existing:
            raise HTTPException(status_code=409, detail=f"Dictionary ID '{dict_id}' already exists")
        await _execute_scene(
            "INSERT INTO ontol_scene_dictionary (id, scene_id, name, code, dictionary_type_id, dictionary_content, translation) VALUES (?,?,?,?,?,?,?)",
            (dict_id, body.scene_id, body.name, body.code, body.dictionary_type_id or None, body.dictionary_content or "", body.translation or None),
        )
        rows = await _query_scene("SELECT * FROM ontol_scene_dictionary WHERE id=?", (dict_id,))
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Create dictionary failed: {e}")


@router.get("/dictionaries/{dict_id}")
async def get_dict(dict_id: str):
    """获取单个词典详情。"""
    try:
        rows = await _query_scene(
            "SELECT * FROM ontol_scene_dictionary WHERE id=? AND delete_flag='0'",
            (dict_id,),
        )
        if not rows:
            raise HTTPException(status_code=404, detail=f"Dictionary {dict_id} not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query dictionary failed: {e}")


@router.post("/scenes/{scene_id}/dictionaries", status_code=201)
async def create_dict(scene_id: str, body: DictCreate):
    """创建词典，id 留空自动生成 UUID。"""
    from business.tool.uuid_gen import new_id
    try:
        dict_id = body.id.strip() if body.id else new_id()
        existing = await _query_scene("SELECT id FROM ontol_scene_dictionary WHERE id=?", (dict_id,))
        if existing:
            raise HTTPException(status_code=409, detail=f"Dictionary ID '{dict_id}' already exists")
        await _execute_scene(
            "INSERT INTO ontol_scene_dictionary (id, scene_id, name, code, dictionary_type_id, dictionary_content, translation) VALUES (?,?,?,?,?,?,?)",
            (dict_id, scene_id, body.name, body.code, body.dictionary_type_id or None, body.dictionary_content or "", body.translation or None),
        )
        rows = await _query_scene("SELECT * FROM ontol_scene_dictionary WHERE id=?", (dict_id,))
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Create dictionary failed: {e}")


@router.put("/dictionaries/{dict_id}")
async def update_dict(dict_id: str, body: DictUpdate):
    """更新词典。"""
    try:
        existing = await _query_scene("SELECT id FROM ontol_scene_dictionary WHERE id=? AND delete_flag='0'", (dict_id,))
        if not existing:
            raise HTTPException(status_code=404, detail=f"Dictionary {dict_id} not found")
        data = body.model_dump(exclude_none=True)
        if data:
            set_clause = ", ".join(f"{k}=?" for k in data)
            values = list(data.values()) + [dict_id]
            await _execute_scene(f"UPDATE ontol_scene_dictionary SET {set_clause} WHERE id=?", tuple(values))
        rows = await _query_scene("SELECT * FROM ontol_scene_dictionary WHERE id=?", (dict_id,))
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update dictionary failed: {e}")


@router.delete("/dictionaries/{dict_id}")
async def delete_dict(dict_id: str, soft: bool = True):
    """删除词典（默认软删除）。"""
    try:
        if soft:
            await _execute_scene("UPDATE ontol_scene_dictionary SET delete_flag='1' WHERE id=?", (dict_id,))
        else:
            await _execute_scene("DELETE FROM ontol_scene_dictionary WHERE id=?", (dict_id,))
        return {"deleted": True, "dict_id": dict_id, "soft": soft}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete dictionary failed: {e}")


# =========================================================================
# 词条分类 CRUD (ontol_dictionary_type)
# =========================================================================

class DictTypeCreate(BaseModel):
    id: str = Field(default="", max_length=32, description="UUID")
    name: str = Field(..., max_length=200, description="字典域名称")
    parent_id: Optional[str] = Field(None, max_length=32, description="父字典域 ID")
    dictionary_description: Optional[str] = Field(None, max_length=500)
    is_system: str = Field(default="0", max_length=1, description="是否系统预设")

class DictTypeUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    parent_id: Optional[str] = Field(None, max_length=32, description="父字典域 ID")
    dictionary_description: Optional[str] = Field(None, max_length=500)
    delete_flag: Optional[str] = Field(None, max_length=2)


@router.get("/dictionary-types")
async def list_dict_types():
    """列出所有词条分类。"""
    try:
        rows = await _query_scene(
            "SELECT * FROM ontol_dictionary_type WHERE delete_flag='0' ORDER BY create_time DESC"
        )
        return rows
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query dictionary types failed: {e}")


@router.get("/dictionary-types/{type_id}")
async def get_dict_type(type_id: str):
    """获取单个词条分类。"""
    try:
        rows = await _query_scene(
            "SELECT * FROM ontol_dictionary_type WHERE id=? AND delete_flag='0'", (type_id,),
        )
        if not rows: raise HTTPException(status_code=404, detail="Not found")
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Query failed: {e}")


@router.post("/dictionary-types", status_code=201)
async def create_dict_type(body: DictTypeCreate):
    """创建词条分类。"""
    from business.tool.uuid_gen import new_id
    try:
        tid = body.id.strip() if body.id else new_id()
        await _execute_scene(
            "INSERT INTO ontol_dictionary_type (id, parent_id, name, dictionary_description, is_system) VALUES (?,?,?,?,?)",
            (tid, body.parent_id or None, body.name, body.dictionary_description or "", body.is_system),
        )
        rows = await _query_scene("SELECT * FROM ontol_dictionary_type WHERE id=?", (tid,))
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Create failed: {e}")


@router.put("/dictionary-types/{type_id}")
async def update_dict_type(type_id: str, body: DictTypeUpdate):
    """更新词条分类。系统预设不可修改。"""
    try:
        existing = await _query_scene("SELECT * FROM ontol_dictionary_type WHERE id=? AND delete_flag='0'", (type_id,))
        if not existing: raise HTTPException(status_code=404, detail="Not found")
        if existing[0].get("is_system") == "1":
            raise HTTPException(status_code=403, detail="系统预设分类不可修改")
        data = body.model_dump(exclude_none=True)
        if data:
            sets = ", ".join(f"{k}=?" for k in data)
            await _execute_scene(f"UPDATE ontol_dictionary_type SET {sets} WHERE id=?", tuple(data.values()) + (type_id,))
        rows = await _query_scene("SELECT * FROM ontol_dictionary_type WHERE id=?", (type_id,))
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Update failed: {e}")


@router.delete("/dictionary-types/{type_id}")
async def delete_dict_type(type_id: str, soft: bool = True):
    """删除词条分类。系统预设不可删除。"""
    try:
        existing = await _query_scene("SELECT is_system FROM ontol_dictionary_type WHERE id=? AND delete_flag='0'", (type_id,))
        if not existing: raise HTTPException(status_code=404, detail="Not found")
        if existing[0].get("is_system") == "1":
            raise HTTPException(status_code=403, detail="系统预设分类不可删除")
        if soft:
            await _execute_scene("UPDATE ontol_dictionary_type SET delete_flag='1' WHERE id=?", (type_id,))
        else:
            await _execute_scene("DELETE FROM ontol_dictionary_type WHERE id=?", (type_id,))
        return {"deleted": True, "type_id": type_id, "soft": soft}
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Delete failed: {e}")


# =========================================================================
# 字典域关联 CRUD (ontol_scene_dictionary_relation)
# =========================================================================

class DictRelationCreate(BaseModel):
    id: str = Field(default="", max_length=32, description="UUID")
    scene_id: str = Field(..., max_length=32, description="场景 ID")
    ontol_dictionary_type_id: Optional[str] = Field(None, max_length=32, description="字典域 ID")
    name: str = Field(default="", max_length=200)
    code: str = Field(default="", max_length=200)

class DictRelationUpdate(BaseModel):
    scene_id: Optional[str] = Field(None, max_length=32)
    ontol_dictionary_type_id: Optional[str] = Field(None, max_length=32)
    name: Optional[str] = Field(None, max_length=200)
    code: Optional[str] = Field(None, max_length=200)
    delete_flag: Optional[str] = Field(None, max_length=2)


@router.get("/dictionary-relations")
async def list_dict_relations(type_id: Optional[str] = None, scene_id: Optional[str] = None):
    """列出字典域关联。可按 type_id 或 scene_id 筛选。"""
    try:
        if type_id:
            rows = await _query_scene(
                "SELECT * FROM ontol_scene_dictionary_relation WHERE ontol_dictionary_type_id=? AND delete_flag='0' ORDER BY create_time DESC",
                (type_id,),
            )
        elif scene_id:
            rows = await _query_scene(
                "SELECT * FROM ontol_scene_dictionary_relation WHERE scene_id=? AND delete_flag='0' ORDER BY create_time DESC",
                (scene_id,),
            )
        else:
            rows = await _query_scene(
                "SELECT * FROM ontol_scene_dictionary_relation WHERE delete_flag='0' ORDER BY create_time DESC"
            )
        return rows
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query failed: {e}")


@router.post("/dictionary-relations", status_code=201)
async def create_dict_relation(body: DictRelationCreate):
    """创建字典域关联。"""
    from business.tool.uuid_gen import new_id
    try:
        rid = body.id.strip() if body.id else new_id()
        await _execute_scene(
            "INSERT INTO ontol_scene_dictionary_relation (id, scene_id, ontol_dictionary_type_id, name, code) VALUES (?,?,?,?,?)",
            (rid, body.scene_id, body.ontol_dictionary_type_id or None, body.name, body.code),
        )
        rows = await _query_scene("SELECT * FROM ontol_scene_dictionary_relation WHERE id=?", (rid,))
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Create failed: {e}")


@router.put("/dictionary-relations/{relation_id}")
async def update_dict_relation(relation_id: str, body: DictRelationUpdate):
    """更新字典域关联。"""
    try:
        existing = await _query_scene("SELECT id FROM ontol_scene_dictionary_relation WHERE id=? AND delete_flag='0'", (relation_id,))
        if not existing: raise HTTPException(status_code=404, detail="Not found")
        data = body.model_dump(exclude_none=True)
        if data:
            sets = ", ".join(f"{k}=?" for k in data)
            await _execute_scene(f"UPDATE ontol_scene_dictionary_relation SET {sets} WHERE id=?", tuple(data.values()) + (relation_id,))
        rows = await _query_scene("SELECT * FROM ontol_scene_dictionary_relation WHERE id=?", (relation_id,))
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Update failed: {e}")


@router.delete("/dictionary-relations/{relation_id}")
async def delete_dict_relation(relation_id: str, soft: bool = True):
    """删除字典域关联。"""
    try:
        if soft:
            await _execute_scene("UPDATE ontol_scene_dictionary_relation SET delete_flag='1' WHERE id=?", (relation_id,))
        else:
            await _execute_scene("DELETE FROM ontol_scene_dictionary_relation WHERE id=?", (relation_id,))
        return {"deleted": True, "relation_id": relation_id, "soft": soft}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete failed: {e}")


# =========================================================================
# LLM 类型配置 CRUD (ontol_llm_type_config)
# =========================================================================

class LLMTypeConfigCreate(BaseModel):
    id: str = Field(default="", max_length=32, description="UUID")
    name: str = Field(..., max_length=200, description="类型名称")
    llm_description: Optional[str] = Field(None, max_length=500)

class LLMTypeConfigUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    llm_description: Optional[str] = Field(None, max_length=500)
    delete_flag: Optional[str] = Field(None, max_length=2)


@router.get("/llm-type-configs")
async def list_llm_type_configs():
    """列出所有 LLM 类型配置。"""
    try:
        rows = await _query_scene(
            "SELECT * FROM ontol_llm_type_config WHERE delete_flag='0' ORDER BY create_time DESC"
        )
        return rows
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query failed: {e}")


@router.get("/llm-type-configs/{config_id}")
async def get_llm_type_config(config_id: str):
    """获取单个类型配置。"""
    try:
        rows = await _query_scene(
            "SELECT * FROM ontol_llm_type_config WHERE id=? AND delete_flag='0'", (config_id,),
        )
        if not rows: raise HTTPException(status_code=404, detail=f"Not found")
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Query failed: {e}")


@router.post("/llm-type-configs", status_code=201)
async def create_llm_type_config(body: LLMTypeConfigCreate):
    """创建 LLM 类型配置。"""
    from business.tool.uuid_gen import new_id
    try:
        cid = body.id.strip() if body.id else new_id()
        await _execute_scene(
            "INSERT INTO ontol_llm_type_config (id, name, llm_description, is_system) VALUES (?,?,?,?)",
            (cid, body.name, body.llm_description or "", "0"),
        )
        rows = await _query_scene("SELECT * FROM ontol_llm_type_config WHERE id=?", (cid,))
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Create failed: {e}")


@router.put("/llm-type-configs/{config_id}")
async def update_llm_type_config(config_id: str, body: LLMTypeConfigUpdate):
    """更新模型分类。"""
    try:
        existing = await _query_scene("SELECT * FROM ontol_llm_type_config WHERE id=? AND delete_flag='0'", (config_id,))
        if not existing: raise HTTPException(status_code=404, detail=f"Not found")
        data = body.model_dump(exclude_none=True)
        if data:
            sets = ", ".join(f"{k}=?" for k in data)
            await _execute_scene(f"UPDATE ontol_llm_type_config SET {sets} WHERE id=?", tuple(data.values()) + (config_id,))
        rows = await _query_scene("SELECT * FROM ontol_llm_type_config WHERE id=?", (config_id,))
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Update failed: {e}")


@router.delete("/llm-type-configs/{config_id}")
async def delete_llm_type_config(config_id: str, soft: bool = True):
    """删除模型分类。"""
    try:
        existing = await _query_scene("SELECT is_system FROM ontol_llm_type_config WHERE id=? AND delete_flag='0'", (config_id,))
        if not existing: raise HTTPException(status_code=404, detail=f"Not found")
        if soft:
            await _execute_scene("UPDATE ontol_llm_type_config SET delete_flag='1' WHERE id=?", (config_id,))
        else:
            await _execute_scene("DELETE FROM ontol_llm_type_config WHERE id=?", (config_id,))
        return {"deleted": True, "config_id": config_id, "soft": soft}
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Delete failed: {e}")


# =========================================================================
# LLM 模型配置 CRUD (ontol_llm_config)
# =========================================================================

class LLMConfigCreate(BaseModel):
    id: str = Field(default="", max_length=32, description="UUID")
    llm_type_config_id: Optional[str] = Field(None, max_length=32, description="所属类型配置ID")
    name: str = Field(..., max_length=200, description="显示名")
    llm_model: Optional[str] = Field(None, max_length=200, description="API模型名（如 deepseek-v4-pro）")
    llm_url: Optional[str] = Field(None, max_length=500, description="调用地址")
    llm_key: Optional[str] = Field(None, max_length=500, description="调用Key")
    llm_description: Optional[str] = Field(None, max_length=500, description="描述说明")
    # [FEAT] LLM 可配置参数 — 不传则走 DB 默认值
    temperature: Optional[float] = Field(None, ge=0, le=2, description="温度 (0-2)")
    max_tokens: Optional[int] = Field(None, ge=1, le=131072, description="最大输出token数")
    timeout: Optional[int] = Field(None, ge=1, le=600, description="超时时间/秒")
    is_default: str = Field(default="0", pattern="^[01]$", description="是否预设模型")

class LLMConfigUpdate(BaseModel):
    llm_type_config_id: Optional[str] = Field(None, max_length=32)
    name: Optional[str] = Field(None, max_length=200)
    llm_model: Optional[str] = Field(None, max_length=200)
    llm_url: Optional[str] = Field(None, max_length=500)
    llm_key: Optional[str] = Field(None, max_length=500)
    llm_description: Optional[str] = Field(None, max_length=500)
    # [FEAT] LLM 可配置参数
    temperature: Optional[float] = Field(None, ge=0, le=2)
    max_tokens: Optional[int] = Field(None, ge=1, le=131072)
    timeout: Optional[int] = Field(None, ge=1, le=600)
    is_default: Optional[str] = Field(None, pattern="^[01]$")
    delete_flag: Optional[str] = Field(None, max_length=2)


@router.get("/llm-configs")
async def list_llm_configs(type_config_id: Optional[str] = None):
    try:
        from business.llm_manage.llm_config_service import list_configs
        return list_configs(type_config_id or "")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query llm configs failed: {e}")


@router.get("/llm-configs/{config_id}")
async def get_llm_config(config_id: str):
    try:
        from business.llm_manage.llm_config_service import get_config
        r = get_config(config_id)
        if not r:
            raise HTTPException(status_code=404, detail=f"Config {config_id} not found")
        return r
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query config failed: {e}")


@router.post("/llm-configs", status_code=201)
async def create_llm_config(body: LLMConfigCreate):
    try:
        from business.llm_manage.llm_config_service import create_config
        return create_config(
            name=body.name,
            llm_type_config_id=body.llm_type_config_id or "",
            llm_model=body.llm_model or "",
            llm_url=body.llm_url or "",
            llm_key=body.llm_key or "",
            llm_description=body.llm_description or "",
            config_id=body.id or "",
            temperature=body.temperature,
            max_tokens=body.max_tokens,
            timeout=body.timeout,
            is_default=body.is_default,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Create config failed: {e}")


@router.put("/llm-configs/{config_id}")
async def update_llm_config(config_id: str, body: LLMConfigUpdate):
    try:
        from business.llm_manage.llm_config_service import update_config
        r = update_config(config_id, body.model_dump(exclude_none=True))
        if not r:
            raise HTTPException(status_code=404, detail=f"Config {config_id} not found")
        return r
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update config failed: {e}")


@router.delete("/llm-configs/{config_id}")
async def delete_llm_config(config_id: str, soft: bool = True):
    try:
        from business.llm_manage.llm_config_service import delete_config
        delete_config(config_id, soft=soft)
        return {"deleted": True, "config_id": config_id, "soft": soft}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete config failed: {e}")


# =========================================================================
# 动态接口类型 CRUD (ontol_dynamic_api_type)
# =========================================================================

class DynamicApiTypeCreate(BaseModel):
    id: str = Field(default="", max_length=32)
    name: str = Field(..., max_length=200)
    function_description: Optional[str] = Field(None, max_length=500)
    is_system: Optional[str] = Field("0", max_length=2)

class DynamicApiTypeUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    function_description: Optional[str] = Field(None, max_length=500)
    is_system: Optional[str] = Field(None, max_length=2)
    delete_flag: Optional[str] = Field(None, max_length=2)


@router.get("/dynamic-api-types")
async def list_dynamic_api_types():
    try:
        rows = await _query_scene(
            "SELECT * FROM ontol_dynamic_api_type WHERE delete_flag='0' ORDER BY create_time DESC"
        )
        return rows
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query failed: {e}")

@router.get("/dynamic-api-types/{type_id}")
async def get_dynamic_api_type(type_id: str):
    try:
        rows = await _query_scene("SELECT * FROM ontol_dynamic_api_type WHERE id=? AND delete_flag='0'", (type_id,))
        if not rows: raise HTTPException(status_code=404, detail=f"Type {type_id} not found")
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Query failed: {e}")

@router.post("/dynamic-api-types", status_code=201)
async def create_dynamic_api_type(body: DynamicApiTypeCreate):
    from business.tool.uuid_gen import new_id
    try:
        tid = body.id.strip() if body.id else new_id()
        await _execute_scene(
            "INSERT INTO ontol_dynamic_api_type (id, name, function_description, is_system) VALUES (?,?,?,?)",
            (tid, body.name, body.function_description or None, body.is_system or "0"),
        )
        rows = await _query_scene("SELECT * FROM ontol_dynamic_api_type WHERE id=?", (tid,))
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Create failed: {e}")

@router.put("/dynamic-api-types/{type_id}")
async def update_dynamic_api_type(type_id: str, body: DynamicApiTypeUpdate):
    try:
        existing = await _query_scene("SELECT id FROM ontol_dynamic_api_type WHERE id=? AND delete_flag='0'", (type_id,))
        if not existing: raise HTTPException(status_code=404, detail=f"Type {type_id} not found")
        data = body.model_dump(exclude_none=True)
        if data:
            sets = ", ".join(f"{k}=?" for k in data)
            await _execute_scene(f"UPDATE ontol_dynamic_api_type SET {sets} WHERE id=?", tuple(data.values()) + (type_id,))
        rows = await _query_scene("SELECT * FROM ontol_dynamic_api_type WHERE id=?", (type_id,))
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Update failed: {e}")

@router.delete("/dynamic-api-types/{type_id}")
async def delete_dynamic_api_type(type_id: str, soft: bool = True):
    """删除接口分类。soft=true 时级联软删除子接口。"""
    try:
        # [FIX] 统计受影响的子接口数量，用于级联删除
        child_count_rows = await _query_scene(
            "SELECT COUNT(*) AS cnt FROM ontol_dynamic_api WHERE dynamic_api_type_id=? AND delete_flag='0'",
            (type_id,)
        )
        child_count = child_count_rows[0]["cnt"] if child_count_rows else 0

        if soft:
            await _execute_scene("UPDATE ontol_dynamic_api_type SET delete_flag='1' WHERE id=?", (type_id,))
            # [FIX] 级联软删除该分类下的所有接口
            if child_count > 0:
                await _execute_scene(
                    "UPDATE ontol_dynamic_api SET delete_flag='1' WHERE dynamic_api_type_id=? AND delete_flag='0'",
                    (type_id,)
                )
        else:
            await _execute_scene("DELETE FROM ontol_dynamic_api WHERE dynamic_api_type_id=?", (type_id,))
            await _execute_scene("DELETE FROM ontol_dynamic_api_type WHERE id=?", (type_id,))
        return {"deleted": True, "type_id": type_id, "soft": soft, "cascaded_apis": child_count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete failed: {e}")


# =========================================================================
# 动态接口 CRUD (ontol_dynamic_api)
# =========================================================================

class DynamicApiCreate(BaseModel):
    id: str = Field(default="", max_length=32)
    dynamic_api_type_id: Optional[str] = Field(None, max_length=32)
    code: str = Field(..., max_length=100, description="接口唯一标识")
    name: str = Field(..., max_length=100, description="接口名称简写")
    dynamic_api_classpath: Optional[str] = Field(None, max_length=255)
    request_type: Optional[str] = Field("00", max_length=2)
    content_type: Optional[str] = Field("00", max_length=2)
    dynamic_api_timeout_ms: Optional[int] = 30000
    dynamic_api_max_retry: Optional[int] = 0
    status: Optional[int] = 1
    description: Optional[str] = None

class DynamicApiUpdate(BaseModel):
    dynamic_api_type_id: Optional[str] = Field(None, max_length=32)
    code: Optional[str] = Field(None, max_length=100)
    name: Optional[str] = Field(None, max_length=100)
    dynamic_api_classpath: Optional[str] = Field(None, max_length=255)
    request_type: Optional[str] = Field(None, max_length=2)
    content_type: Optional[str] = Field(None, max_length=2)
    dynamic_api_timeout_ms: Optional[int] = None
    dynamic_api_max_retry: Optional[int] = None
    status: Optional[int] = None
    description: Optional[str] = None
    delete_flag: Optional[str] = Field(None, max_length=2)


@router.get("/dynamic-apis")
async def list_dynamic_apis():
    try:
        rows = await _query_scene(
            "SELECT * FROM ontol_dynamic_api WHERE delete_flag='0' ORDER BY create_time DESC"
        )
        return rows
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query failed: {e}")

@router.get("/dynamic-apis/{api_id}")
async def get_dynamic_api(api_id: str):
    try:
        rows = await _query_scene("SELECT * FROM ontol_dynamic_api WHERE id=? AND delete_flag='0'", (api_id,))
        if not rows: raise HTTPException(status_code=404, detail=f"Dynamic API {api_id} not found")
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Query failed: {e}")

@router.post("/dynamic-apis", status_code=201)
async def create_dynamic_api(body: DynamicApiCreate):
    from business.tool.uuid_gen import new_id
    try:
        aid = body.id.strip() if body.id else new_id()
        await _execute_scene(
            "INSERT INTO ontol_dynamic_api (id, dynamic_api_type_id, code, name, dynamic_api_classpath, request_type, content_type, dynamic_api_timeout_ms, dynamic_api_max_retry, status, description) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (aid, body.dynamic_api_type_id or None, body.code, body.name, body.dynamic_api_classpath or None, body.request_type or "00", body.content_type or "00", body.dynamic_api_timeout_ms or 30000, body.dynamic_api_max_retry or 0, body.status or 1, body.description or None),
        )
        rows = await _query_scene("SELECT * FROM ontol_dynamic_api WHERE id=?", (aid,))
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Create failed: {e}")

@router.put("/dynamic-apis/{api_id}")
async def update_dynamic_api(api_id: str, body: DynamicApiUpdate):
    try:
        existing = await _query_scene("SELECT id FROM ontol_dynamic_api WHERE id=? AND delete_flag='0'", (api_id,))
        if not existing: raise HTTPException(status_code=404, detail=f"Dynamic API {api_id} not found")
        data = body.model_dump(exclude_none=True)
        if data:
            sets = ", ".join(f"{k}=?" for k in data)
            await _execute_scene(f"UPDATE ontol_dynamic_api SET {sets} WHERE id=?", tuple(data.values()) + (api_id,))
        rows = await _query_scene("SELECT * FROM ontol_dynamic_api WHERE id=?", (api_id,))
        return rows[0]
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=f"Update failed: {e}")

@router.delete("/dynamic-apis/{api_id}")
async def delete_dynamic_api(api_id: str, soft: bool = True):
    try:
        if soft:
            await _execute_scene("UPDATE ontol_dynamic_api SET delete_flag='1' WHERE id=?", (api_id,))
        else:
            await _execute_scene("DELETE FROM ontol_dynamic_api WHERE id=?", (api_id,))
        return {"deleted": True, "api_id": api_id, "soft": soft}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete failed: {e}")


# =========================================================================
# 推演版本管理 CRUD (ontol_cope_config)
# =========================================================================

class CopeVersionCreate(BaseModel):
    name: str = Field(default="", description="副本名称")
    # [CONST] 默认值来自 source_data_status_const.COPE_STATUS_DEFAULT，不硬编码
    cope_version_status: str = Field(default=COPE_STATUS_DEFAULT, description="状态: 00待处理/01推理中/02已推理/03已删除/04阻断/05推理完成")
    cope_mode: str = Field(default="02", description="推演模式: 00=最短路径 01=最优模式 02=全链路模式")
    max_depth: int = Field(default=10, ge=1, le=20, description="推理最高深度 (1~20)")
    description: str = Field(default="", description="描述")
    confidence: float = Field(default=0, ge=0, le=1.0, description="置信度 (0~1.00，0=不校验)")
    precondition: str = Field(default="", description="前置条件（前置属性 DSL）")
    weight_mode: str = Field(default="highest", description="权重模式: highest / lowest（01 最优模式用）")

class CopeVersionUpdate(BaseModel):
    name: Optional[str] = Field(None, description="副本名称")
    cope_version_status: Optional[str] = Field(None, description="状态")
    cope_mode: Optional[str] = Field(None, description="推演模式: 00=最短路径 01=最优模式 02=全链路模式")
    max_depth: Optional[int] = Field(None, ge=1, le=20, description="推理最高深度 (1~20)")
    description: Optional[str] = Field(None, description="描述")
    confidence: Optional[float] = Field(None, ge=0, le=1.0, description="置信度 (0~1.00，0=不校验)")
    precondition: Optional[str] = Field(None, description="前置条件（前置属性 DSL）")
    weight_mode: Optional[str] = Field(None, description="权重模式: highest / lowest（01 最优模式用）")

class CopeVersionRelationUpdate(BaseModel):
    ontol_cope_config_id: str = Field(..., description="副本配置ID")
    init_note_id: str = Field(..., min_length=1, description="初始节点ID（必填）")
    init_note_name: str = Field(default="", description="初始节点名称")
    target_note_id: str = Field(..., min_length=1, description="目标节点ID（必填）")
    target_note_name: str = Field(default="", description="目标节点名称")
    init_rel_id: str = Field(default="", description="初始方向ID")
    init_rel_name: str = Field(default="", description="初始方向名称")


@router.get("/cope-versions")
async def list_cope_versions():
    """查询 ontol_cope_config 所有有效记录。"""
    from infrastructure.db.wargame_repo import list_cope_configs
    try:
        return list_cope_configs()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query cope versions failed: {e}")


@router.post("/cope-versions")
async def create_cope_version(body: CopeVersionCreate):
    """新增副本版本记录。"""
    from business.tool.uuid_gen import new_id
    from infrastructure.db.wargame_repo import insert_cope_config as _create, get_cope_config
    rid = new_id()
    try:
        _create(rid, body.name, body.cope_version_status, body.description, body.confidence, body.cope_mode, body.max_depth, body.precondition, body.weight_mode)
        return get_cope_config(rid) or {"id": rid}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Create cope version failed: {e}")


_COPE_MODE_MAP = {"00": "shortest", "01": "weighted", "02": "downstream"}

class RecloneRequest(BaseModel):
    copy_version: str = Field(..., description="副本ID")
    cope_mode: str = Field(default="00", description="副本模式: 00=最短 01=最优 02=全链路 03=最小代价 04=最大价值")
    init_node_id: str = Field(..., description="初始节点 snowflake_id（必填）")
    target_node_id: str = Field(default="", description="目标节点 snowflake_id（00/01/03/04 模式必填）")
    edge_type: str = Field(default="", description="边类型（02 全链路模式必填）")
    weight_mode: str = Field(default="highest", description="权重模式: highest / lowest（01 最优模式用）")
    cost_prop: str = Field(default="", description="边属性名（03 最小代价模式用，lambda e: float(e.get(cost_prop,0))）")
    value_prop: str = Field(default="", description="边属性名（04 最大价值模式用，lambda e: float(e.get(value_prop,0))）")


@router.post("/cope-versions/{cope_id}/reclone")
async def reclone_cope(cope_id: str, body: RecloneRequest):
    """重新克隆 — 根据副本模式寻路 → 检查公理 → 克隆，不推演。SSE 流式返回。"""
    from business.reasoning.forward_reason.forward_target_chain_reason import reclone_by_cope_mode

    async def _stream():
        async for ev in reclone_by_cope_mode(
            copy_version=cope_id,
            cope_mode=body.cope_mode,
            init_node_id=body.init_node_id,
            target_node_id=body.target_node_id,
            edge_type=body.edge_type,
            weight_mode=body.weight_mode,
            cost_prop=body.cost_prop,
            value_prop=body.value_prop,
        ):
            import json as _json2
            yield f"data: {_json2.dumps({'step': ev.step, 'event': ev.event, 'message': ev.message, 'data': ev.data}, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


class InferByModeRequest(BaseModel):
    copy_version: str = Field(..., description="副本ID")
    cope_mode: str = Field(default="00", description="副本模式: 00=最短 01=最优 02=全链路 03=最小代价 04=最大价值")
    init_node_id: str = Field(..., description="初始节点 snowflake_id（必填）")
    target_node_id: str = Field(default="", description="目标节点 snowflake_id（00/01/03/04 模式必填）")
    edge_type: str = Field(default="", description="边类型（02 全链路模式必填）")
    weight_mode: str = Field(default="highest", description="权重模式: highest / lowest（01 最优模式用）")
    cost_prop: str = Field(default="", description="边属性名（03 最小代价模式用）")
    value_prop: str = Field(default="", description="边属性名（04 最大价值模式用）")
    confidence_threshold: float = Field(default=0.5, ge=0, le=1.0, description="置信度阈值（0=不校验）")
    init_node_props: Optional[dict] = Field(None, description="初始节点属性覆盖 dict（如 {'ontoL_precondition': '...'}，克隆后覆盖种子副本节点）")


@router.post("/cope-versions/{cope_id}/infer-by-mode")
async def infer_cope_by_mode(cope_id: str, body: InferByModeRequest):
    """推演 — 根据副本模式：寻路 → 检查公理 → 克隆 → 推理。SSE 流式返回。"""
    from business.reasoning.forward_reason.forward_target_chain_reason import walk_edge_chain_by_mode

    async def _stream():
        try:
            async for ev in walk_edge_chain_by_mode(
                copy_version=cope_id,
                cope_mode=body.cope_mode,
                init_node_id=body.init_node_id,
                target_node_id=body.target_node_id,
                edge_type=body.edge_type,
                weight_mode=body.weight_mode,
                cost_prop=body.cost_prop,
                value_prop=body.value_prop,
                confidence_threshold=body.confidence_threshold,
                init_node_props=body.init_node_props,
            ):
                import json as _json3
                yield f"data: {_json3.dumps({'step': ev.step, 'event': ev.event, 'message': ev.message, 'data': ev.data}, ensure_ascii=False, default=str)}\n\n"
        except Exception as _ex:
            import json as _json3, traceback as _tb
            errMsg = f"推理异常: {_ex}\\n{_tb.format_exc()}"
            yield f"data: {_json3.dumps({'step': 0, 'event': 'error', 'message': errMsg, 'data': {}}, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


class ReInferRequest(BaseModel):
    init_node_id: str = Field(default="", description="原始图初始节点 snowflake_id（用于定位副本种子节点）")
    confidence_threshold: float = Field(default=0.5, ge=0, le=1.0, description="置信度阈值（0=不校验）")
    edge_chain: list[int] = Field(default=[], description="前端收集的边 snowflake_id 列表（从推理结果卡片提取）")
    init_node_props: Optional[dict] = Field(None, description="初始节点属性覆盖 dict（如 {'ontoL_precondition': '...'}，定位种子副本后覆盖再推理）")


@router.post("/cope-versions/{cope_id}/re-infer")
async def re_infer_cope_route(cope_id: str, body: ReInferRequest):
    """再次推理 — 不重新克隆，直接在已有副本节点上推理。SSE 流式返回。"""
    from business.reasoning.forward_reason.forward_target_chain_reason import re_infer_cope

    async def _stream():
        try:
            async for ev in re_infer_cope(
                copy_version=cope_id,
                init_node_id=body.init_node_id,
                confidence_threshold=body.confidence_threshold,
                edge_chain=body.edge_chain or None,
                init_node_props=body.init_node_props,
            ):
                import json as _json4
                yield f"data: {_json4.dumps({'step': ev.step, 'event': ev.event, 'message': ev.message, 'data': ev.data}, ensure_ascii=False, default=str)}\n\n"
        except Exception as _ex:
            import json as _json4, traceback as _tb
            errMsg = f"再次推理异常: {_ex}\\n{_tb.format_exc()}"
            yield f"data: {_json4.dumps({'step': 0, 'event': 'error', 'message': errMsg, 'data': {}}, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


@router.post("/cope-versions/{cope_id}/align")
async def align_cope_to_base(cope_id: str):
    """推演对齐：将副本空间的节点/边数据同步到原始图。"""
    from business.sandbox_wargame import cope_align as _align
    try:
        return await _align(cope_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Align failed: {e}")


@router.get("/cope-versions/{cope_id}/diff")
async def diff_cope_to_base(cope_id: str):
    """对比副本数据和原始数据的差异。"""
    from business.sandbox_wargame import cope_diff as _diff
    try:
        return await _diff(cope_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Diff failed: {e}")


@router.post("/cope-versions/{cope_id}/diff-apply")
async def apply_diff_to_base(cope_id: str, body: dict):
    """将选中的差异项应用到原始数据。

    body: {selected: [{sf, field, cope_val, kind, type: "node"|"edge"}, ...]}
    路由层负责 sf 字符串→int 转换，service 层只收 int。
    """
    from business.sandbox_wargame import cope_diff_apply as _apply
    selected_raw = body.get("selected", [])
    if not selected_raw:
        raise HTTPException(status_code=400, detail="No selected diffs")
    # 雪花ID转换：前端string → 后端int
    selected = []
    for item in selected_raw:
        converted = {**item}
        sf_str = converted.get("sf", "")
        if sf_str:
            try:
                converted["sf"] = int(sf_str)
            except (ValueError, TypeError):
                pass  # 保留原值，让service层跳过
        selected.append(converted)
    try:
        result = await _apply(cope_id, selected)
        # 差异应用成功后 → 写入副本调整日志
        _log_cope_diff_apply_sync(cope_id, selected_raw, result)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Diff apply failed: {e}")


def _log_cope_diff_apply_sync(cope_id: str, selected_raw: list[dict], result: dict) -> None:
    """将差异应用操作写入副本调整日志（同步，在后台线程执行，失败不抛异常）。"""
    try:
        from infrastructure.db.wargame_repo import get_cope_config
        from infrastructure.db.sqlite_db import get_sqlite_conn
        from business.tool.uuid_gen import new_id
        from business.tool.dateUtils import DateUtils

        # 取副本名称
        cope_meta = get_cope_config(cope_id)
        cope_name = cope_meta.get("name", "") if cope_meta else ""

        conn = get_sqlite_conn()
        now = DateUtils.now()
        log_id = new_id()

        # 主表
        conn._exec(
            "INSERT INTO ontol_cope_change_log(id, name, cope_id, cope_name, change_type, description, create_time) "
            "VALUES(?,?,?,?,?,?,?)",
            (log_id, f"副本差异应用 - {cope_name}", cope_id, cope_name, "01",
             f"从副本空间同步 {result.get('applied_count', 0)} 项差异到原始图", now),
        )

        # 明细
        for i, item in enumerate(selected_raw):
            detail_id = new_id()
            conn._exec(
                "INSERT INTO ontol_cope_change_detail(id, log_id, node_sf, node_name, field_name, old_value, new_value, change_kind, sort_order, create_time) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (detail_id, log_id,
                 item.get("sf", ""), "",
                 item.get("field", ""), "",
                 item.get("cope_val", ""),
                 item.get("kind", "modified"), i, now),
            )
    except Exception:
        import traceback
        traceback.print_exc()
@router.put("/cope-versions/{cope_id}")
async def update_cope_version(cope_id: str, body: CopeVersionUpdate):
    """更新副本版本记录。"""
    from infrastructure.db.wargame_repo import update_cope_config, get_cope_config
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    try:
        update_cope_config(cope_id, updates)
        return get_cope_config(cope_id) or {"id": cope_id, "updated": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update cope version failed: {e}")


@router.delete("/cope-versions/{cope_id}")
async def delete_cope_version(cope_id: str):
    """物理删除副本：先清图节点，再删配置表 + 关联表。"""
    from infrastructure.db.wargame_repo import delete_cope_config_physical
    from infrastructure.graph.neo4j import get_driver

    try:
        # ① 先清除图数据库中的副本节点和边
        node_count = 0
        driver = await get_driver()
        async with driver.session() as session:
            result = await session.run(
                "MATCH (n) WHERE n.copy_version = $cope_id DETACH DELETE n RETURN count(n) AS deleted",
                cope_id=cope_id,
            )
            record = await result.single()
            node_count = record["deleted"] if record else 0
        # ② 再删除副本配置（SQLite）
        delete_cope_config_physical(cope_id)
        return {"deleted": True, "cope_id": cope_id, "node_count": node_count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete cope version failed: {e}")


@router.delete("/cope-versions/nodes/clear-all")
async def delete_all_cope_nodes():
    """清理全部副本节点 — 删除所有带 copy_version 的图节点和边。"""
    from infrastructure.graph.neo4j import get_driver

    try:
        driver = await get_driver()
        async with driver.session() as session:
            result = await session.run(
                "MATCH (n) WHERE n.copy_version IS NOT NULL "
                "WITH n, n.copy_version AS cv "
                "DETACH DELETE n "
                "RETURN count(DISTINCT cv) AS cope_count, count(n) AS node_count"
            )
            record = await result.single()
            cope_count = record["cope_count"] if record else 0
            node_count = record["node_count"] if record else 0
        return {"deleted": True, "cope_count": cope_count, "node_count": node_count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete all cope nodes failed: {e}")


@router.delete("/cope-versions/{cope_id}/nodes")
async def delete_cope_version_nodes(cope_id: str):
    """清空图数据库副本节点。"""
    from infrastructure.graph.neo4j import get_driver

    try:
        driver = await get_driver()
        async with driver.session() as session:
            result = await session.run(
                "MATCH (n) WHERE n.copy_version = $cope_id DETACH DELETE n RETURN count(n) AS deleted",
                cope_id=cope_id,
            )
            record = await result.single()
            count = record["deleted"] if record else 0
        return {"deleted": True, "cope_id": cope_id, "node_count": count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete cope version nodes failed: {e}")


@router.get("/cope-versions/{cope_id}")
async def get_cope_version(cope_id: str):
    """查询单条副本版本记录（JOIN 初始节点关系）。"""
    try:
        rows = await _query_scene(
            "SELECT c.*, r.init_note_id, r.init_note_name, r.target_note_id, r.target_note_name, r.init_rel_id, r.init_rel_name "
            "FROM ontol_cope_config c "
            "LEFT JOIN ontol_cope_version_relation r ON c.id = r.ontol_cope_config_id AND r.delete_flag='0' "
            "WHERE c.id=? AND c.delete_flag='0'",
            (cope_id,),
        )
        if not rows:
            raise HTTPException(status_code=404, detail="Cope version not found")
        return rows[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query cope version failed: {e}")


@router.get("/cope-versions/{cope_id}/graph")
async def get_cope_graph(cope_id: str):
    """
    获取推演副本的图数据（节点+关系）。
    统一按 copy_version=cope_id 查询，只返回属于该副本的节点和边。
    """
    from infrastructure.graph.neo4j import get_driver

    try:
        # 查副本是否存在（JOIN 初始节点关系）
        rows = await _query_scene(
            "SELECT c.*, r.init_note_id, r.init_note_name, r.target_note_id, r.target_note_name, r.init_rel_id, r.init_rel_name "
            "FROM ontol_cope_config c "
            "LEFT JOIN ontol_cope_version_relation r ON c.id = r.ontol_cope_config_id AND r.delete_flag='0' "
            "WHERE c.id=? AND c.delete_flag='0'",
            (cope_id,),
        )
        if not rows:
            raise HTTPException(status_code=404, detail="Cope version not found")
        cope = rows[0]

        driver = await get_driver()
        async with driver.session() as session:
            cypher = """
                MATCH (n)
                WHERE n.copy_version = $cope_id
                OPTIONAL MATCH (n)-[r]-(m)
                WHERE m.copy_version = $cope_id
                RETURN n, collect(DISTINCT {edge: r, node: m}) AS rels
                LIMIT 500
            """
            result = await session.run(cypher, cope_id=cope_id)
            records = [record async for record in result]

        nodes = {}
        edges = {}
        for record in records:
            n = record["n"]
            # snowflake_id 后端 int，禁止 element_id
            n_props = dict(n.items())
            nsf = n_props.get("snowflake_id")
            if nsf is None:
                continue
            nid = str(nsf)
            if nid not in nodes:
                nodes[nid] = {
                    "id": nsf,
                    "labels": list(n.labels),
                    "properties": n_props,
                }
            rels_list = record.get("rels")
            if rels_list:
                for rel_item in rels_list:
                    r = rel_item.get("edge")
                    m = rel_item.get("node")
                    if r is None or m is None:
                        continue
                    m_props = dict(m.items())
                    msf = m_props.get("snowflake_id")
                    if msf is None:
                        continue
                    mid = str(msf)
                    if mid not in nodes:
                        nodes[mid] = {
                            "id": msf,
                            "labels": list(m.labels),
                            "properties": m_props,
                        }
                    r_props = dict(r.items())
                    esf = r_props.get("snowflake_id")
                    ekey = str(esf)
                    if ekey not in edges:
                        edges[ekey] = {
                            "edge_id": esf,
                            "source_id": r.start_node.get("snowflake_id"),
                            "target_id": r.end_node.get("snowflake_id"),
                            "type": r.type,
                            "properties": r_props,
                        }

        return {
            "cope_id": cope_id,
            "cope_version_status": cope.get("cope_version_status", ""),
            "cope_name": cope.get("name", ""),
            "cope_mode": cope.get("cope_mode", "00"),
            "init_note_id": cope.get("init_note_id", ""),
            "init_note_name": cope.get("init_note_name", ""),
            "target_note_id": cope.get("target_note_id", ""),
            "target_note_name": cope.get("target_note_name", ""),
            "init_rel_id": cope.get("init_rel_id", ""),
            "init_rel_name": cope.get("init_rel_name", ""),
            "confidence": float(cope.get("confidence", 0.0)),
            "nodes": list(nodes.values()),
            "edges": list(edges.values()),
            "_debug": "v3_snowflake_id",
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Cope graph query failed: {e}")


# [FEAT] 副本-初始节点关系 API — 路由只做参数+调用，业务逻辑在 business/sandbox_wargame/
@router.get("/cope-versions/{cope_id}/relation")
async def get_cope_version_relation(cope_id: str):
    """查询副本的初始节点关系。"""
    from business.sandbox_wargame import get_cope_relation as _get_rel
    result = _get_rel(cope_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Relation not found")
    return result


@router.put("/cope-versions/{cope_id}/relation")
async def update_cope_version_relation(cope_id: str, body: CopeVersionRelationUpdate):
    """创建/更新副本的初始节点关系。"""
    from business.sandbox_wargame import save_cope_relation as _save_rel
    _save_rel(cope_id, body.init_note_id, body.init_note_name, body.target_note_id, body.target_note_name, body.init_rel_id, body.init_rel_name)
    return {"cope_id": cope_id, "updated": True}


# =========================================================================
# 对话-推演副本绑定 CRUD (ontol_chat_cope_version_relation)
# =========================================================================

class ChatCopeVersionBind(BaseModel):
    chat_id: str = Field(..., description="对话UUID")
    cope_version_id: str = Field(..., description="副本ID")
    cope_type: str = Field("sandbox", description="副本类型: sandbox=普通副本, situation=态势副本")


@router.post("/chat-cope-versions/bind")
async def bind_chat_cope_version(body: ChatCopeVersionBind):
    """将对话绑定到推演副本（先删旧绑定，再插入新绑定）。cope_type: sandbox|situation。"""
    from business.tool.uuid_gen import new_id
    rid = new_id()
    now = DateUtils.now()
    is_situation = (body.cope_type == 'situation')
    bind_table = "ontol_chat_situation_cope_version_relation" if is_situation else "ontol_chat_cope_version_relation"
    try:
        # 先清理旧绑定（同类型表）
        await _execute_scene(
            f"UPDATE {bind_table} SET delete_flag='1' WHERE chat_id=?",
            (body.chat_id,),
        )
        # 插入新绑定
        await _execute_scene(
            f"INSERT INTO {bind_table} (id, name, code, chat_id, cope_version_id, create_time) "
            "VALUES (?,?,?,?,?,?)",
            (rid, '', rid, body.chat_id, body.cope_version_id, now),
        )
        return {"id": rid, "chat_id": body.chat_id, "cope_version_id": body.cope_version_id, "cope_type": body.cope_type}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Bind chat cope version failed: {e}")


@router.get("/chat-cope-versions/{chat_id}")
async def get_chat_cope_version(chat_id: str):
    """查询对话绑定的推演副本（含普通副本 + 态势副本）。"""
    try:
        # 普通副本绑定
        rows = await _query_scene(
            "SELECT r.*, c.name AS cope_name, rel.init_note_name, c.cope_version_status, 'sandbox' AS cope_type "
            "FROM ontol_chat_cope_version_relation r "
            "LEFT JOIN ontol_cope_config c ON r.cope_version_id = c.id "
            "LEFT JOIN ontol_cope_version_relation rel ON r.cope_version_id = rel.ontol_cope_config_id AND rel.delete_flag='0' "
            "WHERE r.chat_id=? AND r.delete_flag='0'",
            (chat_id,),
        )
        # 态势副本绑定
        sit_rows = await _query_scene(
            "SELECT r.*, c.name AS cope_name, rel.init_note_name, c.cope_version_status, 'situation' AS cope_type "
            "FROM ontol_chat_situation_cope_version_relation r "
            "LEFT JOIN ontol_situation_cope_config c ON r.cope_version_id = c.id "
            "LEFT JOIN ontol_situation_cope_version_relation rel ON r.cope_version_id = rel.ontol_situation_cope_config_id AND rel.delete_flag='0' "
            "WHERE r.chat_id=? AND r.delete_flag='0'",
            (chat_id,),
        )
        return (rows or []) + (sit_rows or [])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query chat cope version failed: {e}")


@router.delete("/chat-cope-versions/{relation_id}")
async def unbind_chat_cope_version(relation_id: str, cope_type: str = "sandbox"):
    """删除对话-副本绑定（软删除）。cope_type: sandbox|situation。"""
    bind_table = "ontol_chat_situation_cope_version_relation" if cope_type == 'situation' else "ontol_chat_cope_version_relation"
    try:
        await _execute_scene(
            f"UPDATE {bind_table} SET delete_flag='1' WHERE id=?",
            (relation_id,),
        )
        return {"deleted": True, "relation_id": relation_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unbind chat cope version failed: {e}")


# ═══════════════════════════════════════════════════════════════════════
# 态势模式副本 API — 与 cope-versions 完全独立，使用 situation_repo
# ═══════════════════════════════════════════════════════════════════════


@router.get("/situation-cope-versions")
async def list_situation_cope_versions():
    from infrastructure.db.situation_repo import list_cope_configs as _list
    try:
        return _list()
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"List situation cope versions failed: {e}")


@router.post("/situation-cope-versions")
async def create_situation_cope_version(body: CopeVersionCreate):
    from business.sandbox_wargame.situation_service import create_cope as _create
    return _create(body.name, body.cope_version_status or "00",
                   body.description or "", body.confidence or 0,
                   body.cope_mode or "02", body.max_depth or 10,
                   body.precondition or "", body.weight_mode or "highest")


@router.get("/situation-cope-versions/{cope_id}")
async def get_situation_cope_version(cope_id: str):
    from infrastructure.db.situation_repo import get_cope_config as _get
    cfg = _get(cope_id)
    if not cfg: raise HTTPException(status_code=404, detail="Cope version not found")
    return cfg


@router.put("/situation-cope-versions/{cope_id}")
async def update_situation_cope_version(cope_id: str, body: CopeVersionUpdate):
    """更新态势副本配置。"""
    from infrastructure.db.situation_repo import update_cope_config, get_cope_config
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    try:
        update_cope_config(cope_id, updates)
        return get_cope_config(cope_id) or {"id": cope_id, "updated": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update situation cope version failed: {e}")


@router.get("/situation-cope-versions/{cope_id}/graph")
async def get_situation_cope_version_graph(cope_id: str):
    from business.sandbox_wargame.situation_service import get_cope_graph as _get
    return await _get(cope_id)


@router.get("/situation-cope-versions/{cope_id}/relation")
async def get_situation_cope_relation(cope_id: str):
    from business.sandbox_wargame.situation_service import get_cope_relation as _get_rel
    return _get_rel(cope_id)


@router.put("/situation-cope-versions/{cope_id}/relation")
async def save_situation_cope_relation(cope_id: str, body: CopeVersionRelationUpdate):
    from business.sandbox_wargame.situation_service import save_cope_relation as _save_rel
    _save_rel(cope_id, body.init_note_id, body.init_note_name,
              target_note_id=body.target_note_id or "", target_note_name=body.target_note_name or "",
              init_rel_id=body.init_rel_id or "", init_rel_name=body.init_rel_name or "")
    return {"ok": True, "cope_id": cope_id}


@router.delete("/situation-cope-versions/{cope_id}")
async def delete_situation_cope_version(cope_id: str):
    from business.sandbox_wargame.situation_service import delete_cope as _del
    return await _del(cope_id)


@router.delete("/situation-cope-versions/{cope_id}/nodes")
async def delete_situation_cope_version_nodes(cope_id: str):
    from business.sandbox_wargame.situation_service import delete_cope_nodes as _del_n
    return await _del_n(cope_id)


# =========================================================================
# 审核记录 API — 薄路由，业务逻辑在 business/audit/audit_service.py
# 其他模块可直接 import 业务层函数，无需经过 HTTP
# =========================================================================


@router.get("/audit-logs")
async def list_audit_logs(
    audit_status: Optional[str] = None,
    trigger_source: Optional[str] = None,
    node_id: Optional[str] = None,
    batch_id: Optional[str] = None,
    keyword: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
):
    """分页查询审核记录。"""
    from business.audit import list_audit_logs as _svc_list
    return _svc_list(
        audit_status=audit_status, trigger_source=trigger_source,
        node_id=node_id, batch_id=batch_id, keyword=keyword,
        limit=limit, offset=offset,
    )


@router.get("/audit-logs/{log_id}")
async def get_audit_log(log_id: str):
    """获取单条审核记录。"""
    from business.audit import get_audit_log as _svc_get
    result = _svc_get(log_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Audit log not found")
    return result


@router.post("/audit-logs")
async def create_audit_log(body: dict):
    """创建审核记录（通用 dict 入口，兼容外部调用）。"""
    from business.audit import create_audit_log as _svc_create, AuditLogCreate
    model = AuditLogCreate(**body)
    log_id = _svc_create(model)
    return {"id": log_id, "created": True}


@router.put("/audit-logs/{log_id}")
async def update_audit_log(log_id: str, body: dict):
    """更新审核记录（复核字段+状态）。"""
    from business.audit import update_audit_log as _svc_update, AuditLogUpdate
    model = AuditLogUpdate(**body)
    ok = _svc_update(log_id, model)
    if not ok:
        raise HTTPException(status_code=404, detail="Audit log not found")
    return {"updated": True, "id": log_id}


@router.delete("/audit-logs/{log_id}")
async def delete_audit_log(log_id: str):
    """软删除审核记录。"""
    from business.audit import delete_audit_log as _svc_delete
    _svc_delete(log_id)
    return {"deleted": True, "id": log_id}


@router.post("/audit-logs/{log_id}/approve")
async def approve_pending_import(log_id: str):
    """[FEAT] 审批通过冲突实体 → 导入图数据库。

    从 input_snapshot 解析实体和关系，写入 Memgraph，
    更新 audit_status='01'（AUDIT_STATUS_APPROVED）。
    """
    from business.audit import approve_pending_import as _svc_approve
    result = await _svc_approve(log_id)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("message", "审批失败"))
    return result


@router.post("/audit-logs/{log_id}/reject")
async def reject_pending_import(log_id: str, request: Request):
    """[FEAT] 拒绝冲突实体导入。

    可选 JSON body: {reason: str} — 拒绝原因
    更新 audit_status='02'（AUDIT_STATUS_REJECTED）。
    """
    # 宽容解析 — body 可能为空或非法 JSON
    try:
        body = await request.json()
    except Exception:
        body = {}
    reason = (body or {}).get("reason", "")
    from business.audit import reject_pending_import as _svc_reject
    result = _svc_reject(log_id, reason)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("message", "拒绝失败"))
    return result


# ═══════════════════════════════════════════════════════════════
# 动态常量 API — 供前端动态获取配置常量
# ═══════════════════════════════════════════════════════════════

@router.get("/data-type-constants")
async def get_attr_data_type_constants():
    """返回动态常量映射，供前端下拉框和表格渲染使用。

    前端调用: GET /api/v1/data-type-constants
    返回:
      - default: attr_data_type 默认值
      - attr_data_type: 字段类型编码→中文标签
      - codes: 合法编码列表
      - status_labels: 统一状态编码→中文标签（cope_version_status + copy_state）
      - audit_status_labels: 审核状态编码→中文标签（对齐 audit_status_const.py）
      - audit_subject_labels: 审核主体编码→中文标签（对齐 audit_subject_const.py）
    """
    from business.dynamic_constant.audit_status_const import AUDIT_STATUS_LABEL_CN
    from business.dynamic_constant.audit_subject_const import AUDIT_SUBJECT_LABEL_CN
    return {
        "default": DATA_TYPE_DEFAULT,
        "attr_data_type": dict(DATA_TYPE_LABEL_CN),
        "codes": sorted(DATA_TYPE_CODES),
        "status_labels": dict(STATUS_LABEL_CN),
        "audit_status_labels": dict(AUDIT_STATUS_LABEL_CN),
        "audit_subject_labels": dict(AUDIT_SUBJECT_LABEL_CN),
    }
