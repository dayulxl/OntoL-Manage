"""
Celery 应用 & Beat Scheduler 配置
=================================
基于 ontol_scheduled_jobs 表的动态定时任务调度器。

Beat 启动时从 SQLite 读取所有 is_active=1 的调度记录，
映射为 Celery crontab，动态注入到 beat_schedule 中。

使用方式:
    celery -A business.scheduler.scheduler beat --loglevel=info
    celery -A business.scheduler.scheduler worker --loglevel=info
"""
import json
from typing import Optional

from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver
from celery import Celery
from celery.schedules import crontab
from pydantic import BaseModel, Field



# ═══════════════════════════════════════════════════════════════
# Celery 应用实例
# ═══════════════════════════════════════════════════════════════

celery_app = Celery("ontol_scheduler")

from config.settings import get_settings
_settings = get_settings()

celery_app.conf.update(
    # ── Broker & Backend ──
    broker_url=_settings.redis_uri,
    result_backend=_settings.redis_uri,

    # ── 时区 & 序列化 ──
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],

    # ── Beat 调度 ──
    beat_schedule={},                     # 运行时从 DB 动态填充
    beat_max_loop_interval=30,            # 每 30s 重新扫描 DB 以检测新增/变更

    # ── Worker 配置 ──
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_reject_on_worker_lost=True,

    # ── 自动发现 tasks ──
    imports=["business.scheduler.tasks"],
)


# ═══════════════════════════════════════════════════════════════
# Pydantic 模型
# ═══════════════════════════════════════════════════════════════

class SchedulerConfig(BaseModel):
    """单条调度配置，对应 ontol_scheduled_jobs 表一行。"""
    id: int
    task_name: str = Field(..., min_length=1)
    task_description: str = ""
    cron_expression: str = Field(..., min_length=1)
    timezone: str = "Asia/Shanghai"
    business_params: str = "{}"
    is_active: bool = True

    def to_crontab(self) -> crontab | None:
        """
        将 cron_expression 解析为 Celery crontab 对象。

        支持 5 字段标准 Cron: minute hour day_of_month month_of_year day_of_week。
        返回 None 表示解析失败。
        """
        parts = self.cron_expression.strip().split()
        if len(parts) != 5:
            return None
        try:
            minute, hour, dom, month, dow = parts
            return crontab(
                minute=minute,
                hour=hour,
                day_of_month=dom,
                month_of_year=month,
                day_of_week=dow,
            )
        except (ValueError, TypeError):
            return None


# ═══════════════════════════════════════════════════════════════
# 数据库读取
# ═══════════════════════════════════════════════════════════════

_jobs_repo = BaseRepository(get_driver(), "ontol_scheduled_jobs", pk="id", soft_delete=False, auto_timestamps=False)

def fetch_active_jobs() -> list[SchedulerConfig]:
    """读取所有启用的调度记录。"""
    rows = _jobs_repo.execute_raw_sync(
        "SELECT * FROM ontol_scheduled_jobs WHERE is_active = 1 ORDER BY id"
    )
    results: list[SchedulerConfig] = []
    for r in rows:
        r["is_active"] = bool(r.get("is_active", 1))
        results.append(SchedulerConfig(**r))
    return results


def get_job_by_name(task_name: str) -> Optional[SchedulerConfig]:
    """按 task_name 查询单条调度记录。"""
    rows = _jobs_repo.execute_raw_sync(
        "SELECT * FROM ontol_scheduled_jobs WHERE task_name = ? AND is_active = 1",
        task_name,
    )
    if not rows:
        return None
    row = rows[0]
    row["is_active"] = bool(row.get("is_active", 1))
    return SchedulerConfig(**row)


# ═══════════════════════════════════════════════════════════════
# Beat 调度表构建
# ═══════════════════════════════════════════════════════════════

def load_periodic_tasks() -> dict:
    """
    从 ontol_scheduled_jobs 表加载所有启用任务 → Celery beat_schedule dict。

    Celery Beat 启动时调用此函数，返回的 dict 直接赋值给 beat_schedule。
    """
    schedule: dict = {}
    jobs = fetch_active_jobs()
    for job in jobs:
        ct = job.to_crontab()
        if ct is None:
            continue
        schedule[job.task_name] = {
            "task": "execute_scheduled_task",
            "schedule": ct,
            "args": (job.task_name, job.business_params),
        }
    return schedule


# ═══════════════════════════════════════════════════════════════
# 被 Beat 调用的通用执行入口
# ═══════════════════════════════════════════════════════════════

@celery_app.task(name="execute_scheduled_task")
def execute_scheduled_task(task_name: str, business_params: str = "{}") -> dict:
    """
    Beat Scheduler 通用分发入口。

    从 DB 加载配置 → 解析业务参数 → 通过 celery_app.send_task() 发送到对应 worker。

    Args:
        task_name:       目标 Task 的 name（与 ontol_scheduled_jobs.task_name 一致）
        business_params: JSON 字符串业务参数
    """
    job = get_job_by_name(task_name)
    if job is None:
        return {"status": "skipped", "reason": f"Job '{task_name}' not found or disabled"}

    result = celery_app.send_task(
        task_name,
        kwargs=_parse_params(business_params),
    )
    return {
        "status": "dispatched",
        "task_name": task_name,
        "async_task_id": str(result.id) if result else None,
    }


def _parse_params(business_params: str) -> dict:
    """安全解析业务参数 JSON，解析失败返回空 dict。"""
    try:
        params = json.loads(business_params) if business_params else {}
        return params if isinstance(params, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}
