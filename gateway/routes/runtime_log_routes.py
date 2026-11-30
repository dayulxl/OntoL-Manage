"""运行日志中心的查询接口。"""
import asyncio

from fastapi import APIRouter, HTTPException, Query, Request

from business.runtime_log import get_run_detail, list_logs, list_scenes, summarize_logs
from business.security.auth_service import load_permissions, verify_token
from infrastructure.db.user_repo import find_user_by_id

router = APIRouter(prefix="/runtime-logs", tags=["Runtime Logs"])


async def _require_runtime_log_view(request: Request) -> None:
    """运行日志包含对话内容和工具输入，必须独立于全局中间件执行权限校验。"""
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer ") or not authorization[7:].strip():
        raise HTTPException(status_code=401, detail="未提供认证凭证")
    payload = verify_token(authorization[7:].strip())
    user_id = (payload or {}).get("user_id", "").strip()
    if not user_id:
        raise HTTPException(status_code=401, detail="Token 无效或缺少用户主体")
    user = await asyncio.to_thread(find_user_by_id, user_id)
    if not user or str(user.get("status", "0")) != "1":
        raise HTTPException(status_code=401, detail="用户不存在或已停用")
    permissions = await load_permissions(user_id)
    if "*" not in permissions and "runtime-log:view" not in permissions:
        raise HTTPException(status_code=403, detail="没有查看运行日志的权限")


@router.get("")
async def runtime_logs(
    request: Request,
    scene_id: str = "", category: str = Query(default="", pattern="^(|agent|chat|reasoner)$"),
    status: str = Query(default="", pattern="^(|RUNNING|RECORDED|SUCCEEDED|FAILED|CANCELLED)$"), chat_id: str = "", run_id: str = "",
    page: int = Query(default=1, ge=1), page_size: int = Query(default=50, ge=1, le=200),
):
    await _require_runtime_log_view(request)
    return {"code": 200, "data": await list_logs(scene_id=scene_id, category=category, status=status, chat_id=chat_id, run_id=run_id, page=page, page_size=page_size)}


@router.get("/summary")
async def runtime_log_summary(request: Request, scene_id: str = ""):
    await _require_runtime_log_view(request)
    return {"code": 200, "data": await summarize_logs(scene_id=scene_id)}


@router.get("/scenes")
async def runtime_log_scenes(request: Request):
    await _require_runtime_log_view(request)
    return {"code": 200, "data": await list_scenes()}


@router.get("/{run_id}")
async def runtime_log_detail(request: Request, run_id: str):
    await _require_runtime_log_view(request)
    detail = await get_run_detail(run_id)
    if not detail:
        raise HTTPException(status_code=404, detail="运行记录不存在")
    return {"code": 200, "data": detail}
