"""
任务管理业务服务
---------------
ontol_task 表的 CRUD 操作，所有函数均为同步函数（SQLite 同步驱动）。

调用入口：`from business.dataPipeline.pipelineService import create_task, get_task_list, update_task_sort_order`
"""
import secrets
from typing import Any, Optional

from business.tool.uuid_gen import new_id
from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver

_repo = BaseRepository(get_driver(), "ontol_task", pk="id", soft_delete=True)
_jobs_repo = BaseRepository(get_driver(), "ontol_scheduled_jobs", pk="id", soft_delete=False, auto_timestamps=False)


def _generate_code() -> str:
    """生成任务编码。"""
    from business.tool.dateUtils import DateUtils
    ts = DateUtils.compact()[:14]
    rand = secrets.token_hex(2)
    return f"TASK-{ts}-{rand}"


# ═══════════════════════════════════════════════════════════════════
# 内部 — 定时调度同步
# ═══════════════════════════════════════════════════════════════════

def _sync_scheduled_job(
    task_id: str, task_code: str, task_name: str,
    is_scheduled: str, cron_expression: str,
    schedule_params: str, schedule_timezone: str,
) -> None:
    """同步 ontol_scheduled_jobs 表。"""
    if is_scheduled == "1":
        _jobs_repo.execute_write_sync("DELETE FROM ontol_scheduled_jobs WHERE ontol_task_id=?", task_id)
        _jobs_repo.execute_write_sync(
            "INSERT INTO ontol_scheduled_jobs "
            "(ontol_task_id, task_name, task_description, cron_expression, timezone, business_params, is_active) "
            "VALUES (?, ?, ?, ?, ?, ?, 1)",
            task_id, f"task:{task_code}", task_name, cron_expression, schedule_timezone, schedule_params,
        )
    else:
        _jobs_repo.execute_write_sync("DELETE FROM ontol_scheduled_jobs WHERE ontol_task_id=?", task_id)


# ═══════════════════════════════════════════════════════════════════
# 公共 API
# ═══════════════════════════════════════════════════════════════════

def create_task(
    title: str, description: str = "", priority: int = 3, *,
    is_scheduled: str = "0", cron_expression: str = "",
    schedule_params: str = "", schedule_timezone: str = "Asia/Shanghai",
) -> dict[str, Any]:
    title = (title or "").strip()
    if not title:
        raise ValueError("任务标题不能为空")
    if priority < 1: priority = 1
    elif priority > 5: priority = 5

    task_id = new_id()
    code = _generate_code()
    data = {
        "id": task_id, "name": title, "code": code,
        "description": description, "status": "TODO", "priority": priority,
        "sort_order": 0.0, "is_scheduled": is_scheduled,
        "cron_expression": cron_expression, "schedule_params": schedule_params,
        "schedule_timezone": schedule_timezone,
    }
    _repo.insert_sync(data)
    _sync_scheduled_job(task_id, code, title, is_scheduled, cron_expression, schedule_params, schedule_timezone)
    return _repo.get_by_id_sync(task_id) or {}


def get_task_list() -> list[dict[str, Any]]:
    return _repo.list_rows_sync(order_by="sort_order ASC")


def get_task_by_id(task_id: str) -> Optional[dict[str, Any]]:
    if not task_id: return None
    return _repo.get_by_id_sync(task_id)


def update_task_sort_order(task_id: str, new_sort_order: float) -> bool:
    if not task_id or not (task_id or "").strip():
        raise ValueError("task_id 不能为空")
    if not _repo.get_by_id_sync(task_id):
        return False
    _repo.update_sync(task_id, {"sort_order": new_sort_order})
    return True


def update_task(
    task_id: str, *, title: Optional[str] = None, description: Optional[str] = None,
    status: Optional[str] = None, priority: Optional[int] = None,
    is_scheduled: Optional[str] = None, cron_expression: Optional[str] = None,
    schedule_params: Optional[str] = None, schedule_timezone: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    if not task_id: return None

    fields: dict[str, Any] = {}
    if title is not None:
        title = title.strip()
        if not title: raise ValueError("任务标题不能为空")
        fields["name"] = title
    if description is not None: fields["description"] = description
    if status is not None:
        if status not in ("TODO", "IN_PROGRESS", "DONE"):
            raise ValueError(f"无效状态值: {status}")
        fields["status"] = status
    if priority is not None:
        if priority < 1: priority = 1
        elif priority > 5: priority = 5
        fields["priority"] = priority
    if is_scheduled is not None:
        if is_scheduled not in ("0", "1"):
            raise ValueError("is_scheduled 只能是 '0' 或 '1'")
        fields["is_scheduled"] = is_scheduled
    if cron_expression is not None: fields["cron_expression"] = cron_expression
    if schedule_params is not None: fields["schedule_params"] = schedule_params
    if schedule_timezone is not None: fields["schedule_timezone"] = schedule_timezone

    if not fields:
        return get_task_by_id(task_id)

    existing = _repo.get_by_id_sync(task_id)
    if not existing:
        return None

    _repo.update_sync(task_id, fields)

    # 调度同步
    sched_keys = {"is_scheduled", "cron_expression", "schedule_params", "schedule_timezone"}
    if set(fields) & sched_keys:
        is_s = fields.get("is_scheduled", existing.get("is_scheduled", "0"))
        cron = fields.get("cron_expression", existing.get("cron_expression", ""))
        s_param = fields.get("schedule_params", existing.get("schedule_params", ""))
        s_tz = fields.get("schedule_timezone", existing.get("schedule_timezone", "Asia/Shanghai"))
        _sync_scheduled_job(task_id, existing.get("code") or "", existing.get("name") or "",
                            is_s or "0", cron or "", s_param or "", s_tz or "Asia/Shanghai")

    return _repo.get_by_id_sync(task_id)


def delete_task(task_id: str) -> bool:
    if not task_id: return False
    if not _repo.get_by_id_sync(task_id): return False
    _repo.delete_sync(task_id)
    _jobs_repo.execute_write_sync("DELETE FROM ontol_scheduled_jobs WHERE ontol_task_id=?", task_id)
    return True
