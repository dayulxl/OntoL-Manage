"""
任务管理 API 路由
===============
RESTful API：创建、列表、更新排序（二维表拖拽核心）。

路由层只做参数解析 + 调用业务层 + 格式化 HTTP 响应。
禁止在此层写任何业务逻辑。
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

router = APIRouter(tags=["Task"])


# ═══════════════════════════════════════════════════════════════════
# Pydantic 请求/响应模型
# ═══════════════════════════════════════════════════════════════════

class CreateTaskBody(BaseModel):
    """创建任务请求体。"""
    title: str = Field(..., min_length=1, max_length=200, description="任务标题")
    description: str = Field(default="", description="任务描述")
    priority: int = Field(default=3, ge=1, le=5, description="优先级 1-5")
    # 定时调度字段
    is_scheduled: str = Field(default="0", pattern="^[01]$", description="定时开关: '0' 不启用 | '1' 启用")
    cron_expression: str = Field(default="", description="Cron 表达式，如 '0 3 * * *'")
    schedule_params: str = Field(default="", description="JSON 格式业务参数")
    schedule_timezone: str = Field(default="Asia/Shanghai", description="定时任务时区")


class UpdateSortBody(BaseModel):
    """更新排序权重请求体。"""
    sort_order: float = Field(..., description="新的排序权重值（支持小数插值）")


class UpdateTaskBody(BaseModel):
    """更新任务请求体 — 所有字段可选。"""
    title: str | None = Field(default=None, min_length=1, max_length=200, description="任务标题")
    description: str | None = Field(default=None, description="任务描述")
    status: str | None = Field(default=None, description="状态: TODO / IN_PROGRESS / DONE")
    priority: int | None = Field(default=None, ge=1, le=5, description="优先级 1-5")
    # 定时调度字段
    is_scheduled: str | None = Field(default=None, pattern="^[01]$", description="定时开关: '0' | '1'")
    cron_expression: str | None = Field(default=None, description="Cron 表达式")
    schedule_params: str | None = Field(default=None, description="JSON 格式业务参数")
    schedule_timezone: str | None = Field(default=None, description="定时任务时区")


# ═══════════════════════════════════════════════════════════════════
# API 端点
# ═══════════════════════════════════════════════════════════════════

@router.post("/tasks")
async def create_task(body: CreateTaskBody):
    """
    创建新任务。

    请求体: { title, description?, priority? }
    返回:    { code: 200, data: {...任务对象...} }
    """
    from business.api import create_task as _svc
    try:
        result = _svc(
            body.title, body.description, body.priority,
            is_scheduled=body.is_scheduled,
            cron_expression=body.cron_expression,
            schedule_params=body.schedule_params,
            schedule_timezone=body.schedule_timezone,
        )
        return {"code": 200, "data": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/tasks")
async def list_tasks(keyword: str = Query(default="", description="按标题模糊搜索")):
    """
    获取所有任务列表（按 sort_order ASC 排序）。

    查询参数: keyword — 可选，模糊匹配标题。
    返回:      { code: 200, data: [...任务列表...] }
    """
    from business.api import get_task_list as _svc
    tasks = _svc()
    # 前端模糊搜索 — 服务端过滤（title 对应 name 字段）
    if keyword:
        kw = keyword.strip().lower()
        tasks = [t for t in tasks if kw in t.get("name", "").lower()]
    return {"code": 200, "data": tasks}


@router.get("/tasks/{task_id}")
async def get_task(task_id: str):
    """
    按 ID 获取单个任务。

    返回: { code: 200, data: {...} } 或 404
    """
    from business.api import get_task_by_id as _svc
    result = _svc(task_id)
    if result is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return {"code": 200, "data": result}


@router.put("/tasks/{task_id}")
async def update_task(task_id: str, body: UpdateTaskBody):
    """
    更新任务字段 — 只更新传入的非 None 字段。

    返回: { code: 200, data: {...更新后的任务...} }
    """
    from business.api import update_task as _svc
    try:
        result = _svc(
            task_id,
            title=body.title,
            description=body.description,
            status=body.status,
            priority=body.priority,
            is_scheduled=body.is_scheduled,
            cron_expression=body.cron_expression,
            schedule_params=body.schedule_params,
            schedule_timezone=body.schedule_timezone,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if result is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return {"code": 200, "data": result}


@router.put("/tasks/{task_id}/sort")
async def update_task_sort(task_id: str, body: UpdateSortBody):
    """
    更新任务排序权重 — 二维表拖拽排序核心接口。

    支持浮点插值：在 sort_order=1.0 和 2.0 之间插入时传 1.5。

    返回: { code: 200, message: "ok" } 或 404
    """
    from business.api import update_task_sort_order as _svc
    try:
        ok = _svc(task_id, body.sort_order)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not ok:
        raise HTTPException(status_code=404, detail="任务不存在")
    return {"code": 200, "message": "ok"}


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: str):
    """
    软删除任务。

    返回: { code: 200, message: "ok" } 或 404
    """
    from business.api import delete_task as _svc
    ok = _svc(task_id)
    if not ok:
        raise HTTPException(status_code=404, detail="任务不存在")
    return {"code": 200, "message": "ok"}
