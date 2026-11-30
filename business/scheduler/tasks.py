"""
异步任务函数 — Celery Worker 执行入口
=====================================
定义所有可被 Celery Beat 调度的 Task 函数。

每个任务函数的 `name` 必须与 ontol_scheduled_jobs.task_name 一致，
Beat Scheduler 通过 name 匹配数据库记录来调度执行。
"""
from celery import shared_task


@shared_task(name="demo.heartbeat", bind=True)
def demo_heartbeat(self) -> dict:
    """
    心跳任务 — 验证调度器链路通畅。

    返回值: {status, worker, timestamp}
    """
    return {
        "status": "ok",
        "task_name": self.name,
        "worker": self.request.hostname if self.request else "unknown",
    }


# ═══════════════════════════════════════════════════════════════
# 后续扩展示例：
#
# @shared_task(name="data.sync.workflow", bind=True)
# def data_sync_workflow(self, workflow_id: str = "") -> dict:
#     \"\"\"数据同步工作流，business_params 传入 workflow_id。\"\"\"
#     ...
#
# @shared_task(name="graph.cleanup", bind=True)
# def graph_cleanup(self, max_age_days: int = 30) -> dict:
#     \"\"\"图数据库过期节点清理。\"\"\"
#     ...
# ═══════════════════════════════════════════════════════════════
