"""
任务流程编排服务 — ontol_task_flow / nodes / edges 表 CRUD.
所有 SQL 通过 BaseRepository.execute_raw_sync / execute_write_sync 统一出口。

═══════════════════════════════════════════════════════════
节点间交互规范（强制）
═══════════════════════════════════════════════════════════

1. 所有节点之间的数据交互 **必须使用 JSON 标准格式**，禁止纯字符串拼接或自定义二进制格式。
2. 节点自身数据存入 `node_data`（TEXT, JSON 字符串），边交互协议存入 `edge_data`（TEXT, JSON 字符串）。
3. 节点/边属性面板中用户配置的"描述"等字段也统一序列化到 `node_data` / `edge_data` JSON 内。
4. 后端读写走 `json.dumps(ensure_ascii=False)` / `json.loads()`，前端 `JSON.stringify()` / `JSON.parse()`。

JSON 结构约定：
  node_data = {
    "label":        "节点名称",       # 显示名称
    "nodeType":     "agent",          # 节点视觉类型 (start/end/agent/tool/source/filter/...)
    "flowType":     "04",             # 编排大类: 00=开始 01=结束 02=数据转换 04=智能体
    "description":  "",               # 节点描述
    // 以下为节点间交互协议字段（按节点类型扩展）：
    "inputSchema":  {},               # 输入 JSON Schema（可选）
    "outputSchema": {},               # 输出 JSON Schema（可选）
    "config":       {}                # 节点配置，子节点类型自定义结构
  }

  edge_data = {
    "condition":    "",               # 连线触发条件（DSL 表达式或简单值）
    "mapping":      {},               # 源→目标字段映射
    "description":  ""                # 连线说明
  }
"""
import json
from typing import Any, Optional

from infrastructure.db.base_repo import BaseRepository

# 这三张表使用自增整数主键 + 批量删后插模式，不适合 BaseRepository 的通用 CRUD
# 复杂查询走 execute_raw_sync，写操作走 execute_write_sync
from infrastructure.db.db_driver import get_driver as _gd
_flow = BaseRepository(_gd(), "ontol_task_flow", pk="id", soft_delete=False, auto_timestamps=False)
_nodes = BaseRepository(_gd(), "ontol_task_nodes", pk="id", soft_delete=False, auto_timestamps=False)
_edges = BaseRepository(_gd(), "ontol_task_edges", pk="id", soft_delete=False, auto_timestamps=False)

from business.tool.dateUtils import DateUtils


def _ts() -> str:
    return DateUtils.now()


# ═══════════════════════════════════════════════════════════════════
# Flow CRUD
# ═══════════════════════════════════════════════════════════════════

def get_or_create_flow(task_id: str) -> dict[str, Any]:
    """获取任务的编排流程，不存在则自动创建。"""
    rows = _flow.execute_raw_sync(
        "SELECT * FROM ontol_task_flow WHERE ontol_task_id = ? ORDER BY id LIMIT 1", task_id,
    )
    if rows:
        return rows[0]

    # 自动创建
    now = _ts()
    task_rows = _flow.execute_raw_sync(
        "SELECT name, code FROM ontol_task WHERE id = ?", task_id,
    )
    task_name = task_rows[0]["name"] if task_rows else task_id
    task_code = task_rows[0]["code"] if task_rows else task_id
    flow_key = f"flow:{task_code}"

    _flow.execute_write_sync(
        "INSERT INTO ontol_task_flow (ontol_task_id, flow_name, flow_key, description, "
        "viewport, status, created_at, updated_at) VALUES (?, ?, ?, ?, '{}', 0, ?, ?)",
        task_id, task_name, flow_key, "", now, now,
    )
    return _flow.execute_raw_sync(
        "SELECT * FROM ontol_task_flow WHERE ontol_task_id = ? ORDER BY id LIMIT 1", task_id,
    )[0] or {}


def update_flow_viewport(flow_id: int, viewport: str) -> bool:
    """保存画布视口状态。"""
    _flow.execute_write_sync(
        "UPDATE ontol_task_flow SET viewport = ?, updated_at = ? WHERE id = ?",
        viewport, _ts(), flow_id,
    )
    return True


# ═══════════════════════════════════════════════════════════════════
# Nodes CRUD
# ═══════════════════════════════════════════════════════════════════

def get_flow_nodes(flow_id: int) -> list[dict[str, Any]]:
    return _nodes.execute_raw_sync(
        "SELECT * FROM ontol_task_nodes WHERE flow_id = ? AND is_active = 1 ORDER BY id", flow_id,
    )


def save_flow_nodes(flow_id: int, nodes: list[dict]) -> list[dict[str, Any]]:
    now = _ts()
    # 收集旧配置的 flow_node_id → config 映射（用于重建 FK）
    old_nodes = get_flow_nodes(flow_id)
    old_config_map: dict[str, dict] = {}
    from business.dataPipeline.pipelineNodeConfigService import getConfig
    for on in old_nodes:
        cfg = getConfig(on["id"])
        if cfg:
            old_config_map[on["node_id"]] = cfg

    _nodes.execute_write_sync("DELETE FROM ontol_task_nodes WHERE flow_id = ?", flow_id)
    for n in nodes:
        nd = n.get("node_data") or n.get("data") or {}
        sc = n.get("style_config") or n.get("style") or {}
        pos = n.get("position") or {}
        px = pos.get("x") or n.get("position_x", 0)
        py = pos.get("y") or n.get("position_y", 0)
        ft = n.get("flow_type") or nd.get("flowType") or nd.get("flow_type") or "agent"
        _nodes.execute_write_sync(
            "INSERT INTO ontol_task_nodes "
            "(flow_id, node_id, node_type, flow_type, position_x, position_y, label, node_data, style_config, is_active, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
            flow_id, n.get("node_id") or n.get("id", ""),
            n.get("node_type") or n.get("type", "default"),
            ft, px, py,
            n.get("label") or (nd.get("label", "") if isinstance(nd, dict) else ""),
            json.dumps(nd, ensure_ascii=False) if isinstance(nd, dict) else json.dumps({}),
            json.dumps(sc, ensure_ascii=False) if isinstance(sc, dict) else json.dumps({}),
            now, now,
        )

    # 重建节点配置 — 优先用 node_data.config（前端新配置），其次用旧配置
    new_nodes = get_flow_nodes(flow_id)
    from business.dataPipeline.pipelineNodeConfigService import saveConfig
    for nn in new_nodes:
        nid = nn["node_id"]
        nd = json.loads(nn["node_data"]) if nn["node_data"] else {}
        nodeConfig = nd.get("config")
        if nodeConfig and isinstance(nodeConfig, dict) and nodeConfig:
            # 前端新配置 → 写入 ontol_task_node_config
            configType = nd.get("nodeType", "agent")
            saveConfig(nn["id"], configType, nodeConfig)
        else:
            # 回退到旧配置
            old_cfg = old_config_map.get(nid)
            if old_cfg:
                saveConfig(nn["id"], old_cfg.get("config_type", "source"),
                           old_cfg.get("config_data", {}) if isinstance(old_cfg.get("config_data"), dict) else json.loads(old_cfg.get("config_data", "{}")))
    return new_nodes


# ═══════════════════════════════════════════════════════════════════
# Edges CRUD
# ═══════════════════════════════════════════════════════════════════

def get_flow_edges(flow_id: int) -> list[dict[str, Any]]:
    return _edges.execute_raw_sync(
        "SELECT * FROM ontol_task_edges WHERE flow_id = ? ORDER BY id", flow_id,
    )


def save_flow_edges(flow_id: int, edges: list[dict]) -> list[dict[str, Any]]:
    now = _ts()
    _edges.execute_write_sync("DELETE FROM ontol_task_edges WHERE flow_id = ?", flow_id)
    for e in edges:
        ed = e.get("edge_data") or e.get("data") or {}
        sc = e.get("style_config") or e.get("style") or {}
        _edges.execute_write_sync(
            "INSERT INTO ontol_task_edges "
            "(flow_id, edge_id, source_node_id, target_node_id, source_handle, target_handle, "
            "edge_type, edge_data, style_config, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            flow_id, e.get("edge_id") or e.get("id", ""),
            e.get("source_node_id") or e.get("source", ""),
            e.get("target_node_id") or e.get("target", ""),
            e.get("sourceHandle") or e.get("source_handle") or "",
            e.get("targetHandle") or e.get("target_handle") or "",
            e.get("edge_type") or e.get("type", "default"),
            json.dumps(ed, ensure_ascii=False) if isinstance(ed, dict) else json.dumps({}),
            json.dumps(sc, ensure_ascii=False) if isinstance(sc, dict) else json.dumps({}),
            now, now,
        )
    return get_flow_edges(flow_id)


# ═══════════════════════════════════════════════════════════════════
# Full flow: load / save
# ═══════════════════════════════════════════════════════════════════

def load_flow(task_id: str) -> dict[str, Any]:
    flow = get_or_create_flow(task_id)
    fid = flow["id"]
    db_nodes = get_flow_nodes(fid)
    db_edges = get_flow_edges(fid)

    # 批量加载节点配置
    from business.dataPipeline.pipelineNodeConfigService import getConfigsBatch
    node_ids = [n["id"] for n in db_nodes]
    configs = getConfigsBatch(node_ids) if node_ids else {}

    rf_nodes = []
    for n in db_nodes:
        nd = json.loads(n["node_data"]) if n["node_data"] else {}
        sc = json.loads(n["style_config"]) if n["style_config"] else {}
        # 把分离的配置合回 node data
        cfg = configs.get(n["id"], {})
        if cfg.get("config_data"):
            nd["config"] = cfg["config_data"]
            nd["config_type"] = cfg.get("config_type", "")
        rf_nodes.append({
            "id": n["node_id"], "type": n["node_type"],
            "position": {"x": n["position_x"], "y": n["position_y"]},
            "data": {**nd, "label": n["label"] or nd.get("label", ""),
                     "flowType": n.get("flow_type", "agent"), "flow_type": n.get("flow_type", "agent")},
            "style": sc if sc else None,
        })

    rf_edges = []
    for e in db_edges:
        ed = json.loads(e["edge_data"]) if e["edge_data"] else {}
        sc = json.loads(e["style_config"]) if e["style_config"] else {}
        rf_edges.append({
            "id": e["edge_id"], "type": e["edge_type"] if e["edge_type"] != "default" else None,
            "source": e["source_node_id"], "target": e["target_node_id"],
            "sourceHandle": e["source_handle"] or None, "targetHandle": e["target_handle"] or None,
            "data": ed if ed else None, "style": sc if sc else None,
        })

    return {
        "flow": {"id": flow["id"], "flow_name": flow["flow_name"], "flow_key": flow["flow_key"],
                 "status": flow["status"],
                 "viewport": json.loads(flow["viewport"]) if flow["viewport"] else {"x": 0, "y": 0, "zoom": 1}},
        "nodes": rf_nodes, "edges": rf_edges,
    }


def save_flow_full(task_id: str, nodes: list[dict], edges: list[dict],
                   viewport: Optional[dict] = None) -> dict[str, Any]:
    flow = get_or_create_flow(task_id)
    fid = flow["id"]
    if viewport:
        update_flow_viewport(fid, json.dumps(viewport, ensure_ascii=False))
    save_flow_nodes(fid, nodes)
    save_flow_edges(fid, edges)
    return load_flow(task_id)
