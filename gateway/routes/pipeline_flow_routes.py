"""
任务编排 Flow API 路由 — ReactFlow 画布 + 执行引擎
==================================================
GET  /task-flows/{task_id}              — 加载完整流程
POST /task-flows/{task_id}              — 全量保存
POST /task-flows/{task_id}/run          — 启动执行 (同步,返回全量结果)
GET  /task-flows/{task_id}/executions   — 历史执行列表
GET  /task-flows/{task_id}/executions/{eid} — 单次执行详情
GET  /task-node-types                   — 节点类型列表
GET/POST/DELETE /task-node-config/{id}  — 节点运行时配置 CRUD
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from gateway.middleware.auth import request_context

router = APIRouter(tags=["TaskFlow"])


class SaveFlowBody(BaseModel):
    nodes: list[dict] = Field(default_factory=list)
    edges: list[dict] = Field(default_factory=list)
    viewport: dict | None = Field(default=None)


# ═══════════════════════════════════════
# Flow CRUD
# ═══════════════════════════════════════

@router.get("/task-flows/{task_id}")
async def load_flow(task_id: str):
    from business.dataPipeline.pipelineFlowService import load_flow as _svc
    try:
        return {"code": 200, "data": _svc(task_id)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/task-flows/{task_id}")
async def save_flow(task_id: str, body: SaveFlowBody):
    """保存画布 — 先捕获旧状态，保存，再写画布变更日志。"""
    from business.dataPipeline.pipelineFlowService import save_flow_full as _svc
    from business.dataPipeline.pipelineFlowService import get_or_create_flow, get_flow_nodes, get_flow_edges
    try:
        # 保存前捕获旧状态（用于 diff）
        flow = get_or_create_flow(task_id)
        fid = flow["id"]
        old_nodes = get_flow_nodes(fid)
        old_edges = get_flow_edges(fid)

        # 全量保存
        result = _svc(task_id, body.nodes, body.edges, body.viewport)

        # 保存后取新状态 + 写画布变更日志（fire-and-forget，不阻塞响应）
        new_nodes = get_flow_nodes(fid)
        new_edges = get_flow_edges(fid)
        ctx = request_context.get()
        create_user = ctx.get("username", "") if ctx else ""
        import asyncio
        asyncio.create_task(_log_pipeline_canvas_save(
            task_id, flow, old_nodes, old_edges, new_nodes, new_edges, create_user
        ))

        return {"code": 200, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ═══════════════════════════════════════
# Execution
# ═══════════════════════════════════════

@router.post("/task-flows/{task_id}/run")
async def run_flow(task_id: str):
    """执行管道 — 启动 DAG 执行，返回完整结果，执行后写管道数据变更日志。"""
    from business.dataPipeline.pipelineExecutionService import runFlow as _svc
    from business.dataPipeline.pipelineFlowService import get_or_create_flow
    try:
        result = _svc(task_id)

        # 执行后写管道数据变更日志（fire-and-forget，不阻塞响应）
        flow = get_or_create_flow(task_id)
        ctx = request_context.get()
        create_user = ctx.get("username", "") if ctx else ""
        import asyncio
        asyncio.create_task(_log_pipeline_execution(task_id, flow, result, create_user))

        return {"code": 200, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/task-flows/{task_id}/executions")
async def list_executions(task_id: str):
    from business.dataPipeline.pipelineExecutionService import listExecutions as _svc
    try:
        return {"code": 200, "data": _svc(task_id)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/task-flows/{task_id}/executions/{execution_id}")
async def get_execution(execution_id: str):
    from business.dataPipeline.pipelineExecutionService import getExecution as _svc
    try:
        result = _svc(execution_id)
        return {"code": 200, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ═══════════════════════════════════════
# Node Types
# ═══════════════════════════════════════

@router.get("/task-node-types")
async def list_node_types():
    from business.task import listNodeTypes as _svc
    try:
        return {"code": 200, "data": _svc()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ═══════════════════════════════════════
# Node Config CRUD
# ═══════════════════════════════════════

@router.get("/task-node-config/{flow_node_id}")
async def get_node_config(flow_node_id: int):
    from business.task import getConfig as _svc
    try:
        result = _svc(flow_node_id)
        return {"code": 200, "data": result or {}}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class SaveNodeConfigBody(BaseModel):
    config_type: str = Field(default="source")
    config_data: dict = Field(default_factory=dict)


@router.post("/task-node-config/{flow_node_id}")
async def save_node_config(flow_node_id: int, body: SaveNodeConfigBody):
    from business.task import saveConfig as _svc
    try:
        return {"code": 200, "data": _svc(flow_node_id, body.config_type, body.config_data)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/task-node-config/{flow_node_id}")
async def delete_node_config(flow_node_id: int):
    from business.task import deleteConfig as _svc
    try:
        _svc(flow_node_id)
        return {"code": 200, "data": "ok"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ═══════════════════════════════════════════════════════════════════
# 管道数据变更日志（内部辅助函数）
# ═══════════════════════════════════════════════════════════════════

async def _log_pipeline_execution(
    task_id: str,
    flow: dict,
    result: dict,
    create_user: str,
) -> None:
    """管道执行完成后，将 DAG 各节点的数据操作写入 ontol_pipeline_change_log。

    作为后台任务 fire-and-forget 执行，失败不阻塞主响应。
    """
    from business.updateLog import insert_pipeline_change

    # pipeline_id 取 task_id（ontol_task.id，与卡片 UUID 一致，日志页可筛选）
    pipeline_id = task_id
    pipeline_name = flow.get("flow_name", "")

    # 从执行结果提取各节点的数据操作详情
    node_exes = result.get("node_executions", [])
    details: list[dict] = []

    for ne in node_exes:
        nid = ne.get("node_id", "")
        ntype = ne.get("node_type", "")
        nlabel = ne.get("label", "")
        nmsg = ne.get("msg", "")
        nresult = ne.get("result", {})

        # 按节点类型记录数据操作详情
        if ntype == "source" or ntype == "sourceData":
            count = nresult.get("count", 0)
            details.append({
                "field_name": f"node:{nid}",
                "field_label": f"[数据源] {nlabel or nid}",
                "old_value": "",
                "new_value": f"查询返回 {count} 条数据",
                "change_kind": "modified",
            })
        elif ntype == "filter":
            total = nresult.get("total", 0)
            matched = nresult.get("matched", 0)
            details.append({
                "field_name": f"node:{nid}",
                "field_label": f"[过滤] {nlabel or nid}",
                "old_value": f"输入 {total} 条",
                "new_value": f"输出 {matched} 条",
                "change_kind": "modified",
            })
        elif ntype == "transform":
            mapped = nresult.get("mapped", 0)
            details.append({
                "field_name": f"node:{nid}",
                "field_label": f"[转换] {nlabel or nid}",
                "old_value": "",
                "new_value": f"映射 {mapped} 条",
                "change_kind": "modified",
            })
        elif ntype == "sink":
            imported = nresult.get("imported", 0)
            total = nresult.get("total", 0)
            ont_type = nresult.get("ont_type", "")
            details.append({
                "field_name": f"node:{nid}",
                "field_label": f"[写入] {nlabel or nid}",
                "old_value": "",
                "new_value": f"写入 Memgraph: {imported}/{total} 条 (ont_type={ont_type})",
                "change_kind": "modified",
            })
        elif ntype == "agent":
            details.append({
                "field_name": f"node:{nid}",
                "field_label": f"[智能体] {nlabel or nid}",
                "old_value": "",
                "new_value": nmsg[:500],
                "change_kind": "modified",
            })
        elif ntype == "tool":
            details.append({
                "field_name": f"node:{nid}",
                "field_label": f"[工具] {nlabel or nid}",
                "old_value": "",
                "new_value": nmsg[:500],
                "change_kind": "modified",
            })
        elif ntype in ("join", "aggregate", "router", "start", "end"):
            details.append({
                "field_name": f"node:{nid}",
                "field_label": f"[{ntype}] {nlabel or nid}",
                "old_value": "",
                "new_value": nmsg[:500],
                "change_kind": "modified",
            })

    # 失败节点单独记录
    failed = [ne for ne in node_exes if ne.get("status", 0) == 3]
    for ne in failed:
        nid = ne.get("node_id", "")
        nlabel = ne.get("label", "")
        details.append({
            "field_name": f"node:{nid}",
            "field_label": f"[失败] {nlabel or nid}",
            "old_value": "",
            "new_value": ne.get("msg", "")[:500],
            "change_kind": "modified",
        })

    # 汇总描述
    total_nodes = len(node_exes)
    success_count = sum(1 for ne in node_exes if ne.get("status", 0) == 2)
    fail_count = len(failed)
    exec_status = result.get("status", 0)
    status_text = "成功" if exec_status == 1 else ("失败" if exec_status == 2 else "运行中")
    description = f"管道执行{status_text}，{total_nodes} 个节点，成功 {success_count}，失败 {fail_count}"

    await insert_pipeline_change(
        name=f"管道执行 - {pipeline_name}",
        pipeline_id=pipeline_id,
        pipeline_name=pipeline_name,
        change_type="01",
        description=description,
        details=details if details else None,
        create_user=create_user,
    )


# ═══════════════════════════════════════════════════════════════════
# 管道画布变更日志（内部辅助函数）
# ═══════════════════════════════════════════════════════════════════

async def _log_pipeline_canvas_save(
    task_id: str,
    flow: dict,
    old_nodes: list[dict],
    old_edges: list[dict],
    new_nodes: list[dict],
    new_edges: list[dict],
    create_user: str,
) -> None:
    """对比新旧画布状态，将画布结构变更写入 ontol_pipeline_canvas_change_log。

    作为后台任务 fire-and-forget 执行，失败不阻塞主响应。
    """
    from business.updateLog import insert_pipeline_canvas_change

    # pipeline_id 取 task_id（ontol_task.id，与卡片 UUID 一致）
    pipeline_id = task_id
    pipeline_name = flow.get("flow_name", "")

    # 构建旧/新 node 映射（key = node_id）
    old_node_map: dict[str, dict] = {n["node_id"]: n for n in old_nodes}
    new_node_map: dict[str, dict] = {}
    for n in new_nodes:
        nid = n.get("node_id", "")
        new_node_map[nid] = n

    # 构建旧/新 edge 映射（key = edge_id）
    old_edge_map: dict[str, dict] = {e["edge_id"]: e for e in old_edges}
    new_edge_map: dict[str, dict] = {}
    for e in new_edges:
        eid = e.get("edge_id", "")
        new_edge_map[eid] = e

    details: list[dict] = []

    # ── 对比节点变更 ──
    all_node_ids = set(old_node_map.keys()) | set(new_node_map.keys())
    for nid in all_node_ids:
        old = old_node_map.get(nid)
        new = new_node_map.get(nid)
        if old and new:
            old_label = old.get("label", "")
            new_label = new.get("label", "")
            old_type = old.get("node_type", "")
            new_type = new.get("node_type", "")
            old_flow_type = old.get("flow_type", "")
            new_flow_type = new.get("flow_type", "")
            old_pos = f"{old.get('position_x', 0)},{old.get('position_y', 0)}"
            new_pos = f"{new.get('position_x', 0)},{new.get('position_y', 0)}"
            if (old_label != new_label or old_type != new_type
                    or old_flow_type != new_flow_type or old_pos != new_pos):
                details.append({
                    "field_name": f"node:{nid}",
                    "field_label": f"节点 {new_label or nid}",
                    "old_value": f"label={old_label}, type={old_type}, flow_type={old_flow_type}, pos=({old_pos})",
                    "new_value": f"label={new_label}, type={new_type}, flow_type={new_flow_type}, pos=({new_pos})",
                    "change_kind": "modified",
                })
        elif new and not old:
            details.append({
                "field_name": f"node:{nid}",
                "field_label": f"节点 {new.get('label', nid)}",
                "old_value": "",
                "new_value": f"新增 {new.get('node_type', '')}",
                "change_kind": "added",
            })
        elif old and not new:
            details.append({
                "field_name": f"node:{nid}",
                "field_label": f"节点 {old.get('label', nid)}",
                "old_value": old.get("label", ""),
                "new_value": "",
                "change_kind": "removed",
            })

    # ── 对比连线变更 ──
    all_edge_ids = set(old_edge_map.keys()) | set(new_edge_map.keys())
    for eid in all_edge_ids:
        old = old_edge_map.get(eid)
        new = new_edge_map.get(eid)
        if old and new:
            old_src = old.get("source_node_id", "")
            new_src = new.get("source_node_id", "")
            old_tgt = old.get("target_node_id", "")
            new_tgt = new.get("target_node_id", "")
            old_etype = old.get("edge_type", "")
            new_etype = new.get("edge_type", "")
            if old_src != new_src or old_tgt != new_tgt or old_etype != new_etype:
                details.append({
                    "field_name": f"edge:{eid}",
                    "field_label": f"连线 {eid}",
                    "old_value": f"src={old_src}, tgt={old_tgt}, type={old_etype}",
                    "new_value": f"src={new_src}, tgt={new_tgt}, type={new_etype}",
                    "change_kind": "modified",
                })
        elif new and not old:
            details.append({
                "field_name": f"edge:{eid}",
                "field_label": f"连线 {eid}",
                "old_value": "",
                "new_value": f"新增 {new.get('source_node_id', '')}→{new.get('target_node_id', '')}",
                "change_kind": "added",
            })
        elif old and not new:
            details.append({
                "field_name": f"edge:{eid}",
                "field_label": f"连线 {eid}",
                "old_value": f"{old.get('source_node_id', '')}→{old.get('target_node_id', '')}",
                "new_value": "",
                "change_kind": "removed",
            })

    # ── 汇总描述 ──
    added_nodes = sum(1 for d in details if d["change_kind"] == "added" and d["field_name"].startswith("node:"))
    removed_nodes = sum(1 for d in details if d["change_kind"] == "removed" and d["field_name"].startswith("node:"))
    modified_nodes = sum(1 for d in details if d["change_kind"] == "modified" and d["field_name"].startswith("node:"))
    added_edges = sum(1 for d in details if d["change_kind"] == "added" and d["field_name"].startswith("edge:"))
    removed_edges = sum(1 for d in details if d["change_kind"] == "removed" and d["field_name"].startswith("edge:"))
    modified_edges = sum(1 for d in details if d["change_kind"] == "modified" and d["field_name"].startswith("edge:"))

    desc_parts = []
    if added_nodes:
        desc_parts.append(f"新增{added_nodes}个节点")
    if removed_nodes:
        desc_parts.append(f"删除{removed_nodes}个节点")
    if modified_nodes:
        desc_parts.append(f"修改{modified_nodes}个节点")
    if added_edges:
        desc_parts.append(f"新增{added_edges}条连线")
    if removed_edges:
        desc_parts.append(f"删除{removed_edges}条连线")
    if modified_edges:
        desc_parts.append(f"修改{modified_edges}条连线")
    description = "，".join(desc_parts) if desc_parts else "画布保存（无结构变化）"

    await insert_pipeline_canvas_change(
        name=f"画布保存 - {pipeline_name}",
        pipeline_id=pipeline_id,
        pipeline_name=pipeline_name,
        change_type="01",
        description=description,
        details=details if details else None,
        create_user=create_user,
    )
