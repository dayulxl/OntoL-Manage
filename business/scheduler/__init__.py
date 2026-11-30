"""
调度器业务域 — Celery Beat 定时任务管理。

提供基于 ontol_scheduled_jobs 表的动态定时任务加载与执行。
其他模块调用入口：
    from business.scheduler import celery_app, load_periodic_tasks
"""
from business.scheduler.scheduler import celery_app, SchedulerConfig, load_periodic_tasks, execute_scheduled_task
from business.scheduler.tasks import demo_heartbeat
