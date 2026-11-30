"""
项目管理业务服务
--------------
ontol_project_management 表的 CRUD 操作。
"""
from typing import Any, Optional

from business.tool.dateUtils import DateUtils
from business.tool.uuid_gen import new_id
from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver

_repo = BaseRepository(get_driver(), "ontol_project_management", pk="id", soft_delete=True)


# ═══════════════════════════════════════════════════════════════════
# CRUD
# ═══════════════════════════════════════════════════════════════════

def create_project(name: str, code: str = "", project_desc: str = "",
                   biz_data_path: str = "", graph_data_path: str = "") -> dict:
    """创建项目。code 为空时自动生成。"""
    pid = new_id()
    if not code:
        code = f"PROJ-{DateUtils.compact()}"
    data = {
        "id": pid, "name": name, "code": code,
        "project_desc": project_desc, "status": "0",
        "biz_data_path": biz_data_path, "graph_data_path": graph_data_path,
    }
    _repo.insert_sync(data)
    return _repo.get_by_id_sync(pid) or {}


def get_project_list(keyword: str = "") -> list[dict]:
    """获取项目列表。"""
    if keyword:
        return _repo.execute_raw_sync(
            "SELECT * FROM ontol_project_management WHERE delete_flag='0' "
            "AND (name LIKE ? OR code LIKE ? OR project_desc LIKE ?) ORDER BY create_time DESC",
            f"%{keyword}%", f"%{keyword}%", f"%{keyword}%",
        )
    return _repo.list_rows_sync(order_by="create_time DESC")


def get_project_by_id(pid: str) -> Optional[dict]:
    """按 ID 获取项目。"""
    return _repo.get_by_id_sync(pid)


def update_project(pid: str, **kwargs) -> Optional[dict]:
    """更新项目字段。"""
    allowed = {"name", "code", "project_desc", "status",
                "biz_data_path", "graph_data_path"}
    updates = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
    if not updates:
        return get_project_by_id(pid)

    # code 唯一性检查
    if "code" in updates and updates["code"]:
        existing = _repo.execute_raw_sync(
            "SELECT id FROM ontol_project_management "
            "WHERE code=? AND delete_flag='0' AND id!=?",
            updates["code"], pid,
        )
        if existing:
            raise ValueError(f"项目编码 '{updates['code']}' 已存在")

    _repo.update_sync(pid, updates)
    return _repo.get_by_id_sync(pid)


def delete_project(pid: str) -> bool:
    """物理删除项目。"""
    _repo.execute_write_sync("DELETE FROM ontol_project_management WHERE id=?", pid)
    return True
