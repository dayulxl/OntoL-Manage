"""
任务节点运行时配置服务 — ontol_task_node_config 表 CRUD。
每个画布节点的具体运行参数（数据源ID / 查询SQL / 字段映射 / LLM参数等）
与 node_data（画布坐标+标签）物理分离，便于查询和管理。
"""
import json
from typing import Any, Optional

from business.tool.dateUtils import DateUtils
from business.tool.uuid_gen import new_id
from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver as _gd

_repo = BaseRepository(_gd(), "ontol_task_node_config", pk="id", soft_delete=True, auto_timestamps=True)


# ═══════════════════════════════════════════════════════════════════
# Queries
# ═══════════════════════════════════════════════════════════════════

def getConfig(flowNodeId: int) -> dict[str, Any] | None:
    """获取指定画布节点的运行时配置。"""
    rows = _repo.execute_raw_sync(
        "SELECT * FROM ontol_task_node_config WHERE flow_node_id=? AND delete_flag='0' ORDER BY id DESC LIMIT 1",
        flowNodeId,
    )
    if not rows:
        return None
    r = rows[0]
    if r.get("config_data"):
        r["config_data"] = json.loads(r["config_data"]) if isinstance(r["config_data"], str) else r["config_data"]
    return r


def getConfigsBatch(flowNodeIds: list[int]) -> dict[int, dict]:
    """批量获取节点配置 — key=flow_node_id。"""
    if not flowNodeIds:
        return {}
    placeholders = ",".join(["?"] * len(flowNodeIds))
    rows = _repo.execute_raw_sync(
        f"SELECT * FROM ontol_task_node_config WHERE flow_node_id IN ({placeholders}) AND delete_flag='0'",
        *flowNodeIds,
    )
    result: dict[int, dict] = {}
    for r in rows:
        if r.get("config_data"):
            r["config_data"] = json.loads(r["config_data"]) if isinstance(r["config_data"], str) else r["config_data"]
        result[r["flow_node_id"]] = r
    return result


def saveConfig(flowNodeId: int, configType: str, configData: dict) -> dict[str, Any]:
    """创建或更新节点配置（upsert by flow_node_id）。"""
    existing = getConfig(flowNodeId)
    if existing:
        _repo.update_sync(existing["id"], {
            "config_type": configType,
            "config_data": json.dumps(configData, ensure_ascii=False),
        })
        return getConfig(flowNodeId) or {}
    else:
        rid = new_id()
        _repo.insert_sync({
            "id": rid,
            "flow_node_id": flowNodeId,
            "config_type": configType,
            "config_data": json.dumps(configData, ensure_ascii=False),
        })
        return getConfig(flowNodeId) or {}


def deleteConfig(flowNodeId: int) -> bool:
    """删除节点配置（软删除）。"""
    existing = getConfig(flowNodeId)
    if existing:
        _repo.delete_sync(existing["id"])
    return True


# ═══════════════════════════════════════════════════════════════════
# Source / Sink 便捷构造
# ═══════════════════════════════════════════════════════════════════

def buildSourceConfig(datasourceId: str = "", datasourceName: str = "", tableName: str = "",
                       query: str = "", params: dict | None = None) -> dict:
    """构造 source 节点配置 JSON。"""
    return {
        "datasource_id": datasourceId,
        "datasource_name": datasourceName,
        "table_name": tableName,
        "query": query,
        "params": params or {},
    }
