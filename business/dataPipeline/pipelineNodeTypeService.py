"""
任务节点类型服务 — ontol_task_node_type 表只读查询。
节点类型元数据（名称/编码/分组/JSON Schema）由种子数据写入，供前端画布面板加载。
"""
import json
from typing import Any

from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver as _gd

_repo = BaseRepository(_gd(), "ontol_task_node_type", pk="id", soft_delete=True, auto_timestamps=False)


# ═══════════════════════════════════════════════════════════════════
# Queries
# ═══════════════════════════════════════════════════════════════════

def listNodeTypes() -> list[dict[str, Any]]:
    """获取全部启用的节点类型，按 flow_type + sort_order 排序。"""
    rows = _repo.execute_raw_sync(
        "SELECT * FROM ontol_task_node_type WHERE delete_flag='0' ORDER BY flow_type, sort_order"
    )
    for r in rows:
        if r.get("input_schema"):
            r["input_schema"] = json.loads(r["input_schema"]) if isinstance(r["input_schema"], str) else r["input_schema"]
        if r.get("output_schema"):
            r["output_schema"] = json.loads(r["output_schema"]) if isinstance(r["output_schema"], str) else r["output_schema"]
    return rows


def getNodeTypeByCode(code: str) -> dict[str, Any] | None:
    """按编码获取单个节点类型定义。"""
    rows = _repo.execute_raw_sync(
        "SELECT * FROM ontol_task_node_type WHERE code=? AND delete_flag='0'", code
    )
    if not rows:
        return None
    r = rows[0]
    if r.get("input_schema"):
        r["input_schema"] = json.loads(r["input_schema"]) if isinstance(r["input_schema"], str) else r["input_schema"]
    if r.get("output_schema"):
        r["output_schema"] = json.loads(r["output_schema"]) if isinstance(r["output_schema"], str) else r["output_schema"]
    return r
