"""MCP 服务管理 API。"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from business.mcp import management_service as service
from business.security.auth_service import load_permissions, verify_token
from infrastructure.db.user_repo import find_user_by_id

router = APIRouter(prefix="/mcp", tags=["MCP Management"])


class MCPServerPayload(BaseModel):
    name: str = ""
    description: str = ""
    transport: str = "sse"
    endpoint: str = ""
    command: str = ""
    args: list[str] | None = None
    headers: dict[str, str] | None = None
    env: dict[str, str] | None = None
    working_directory: str = ""
    timeout_seconds: int = Field(default=30, ge=1, le=600)
    retry_count: int = Field(default=3, ge=1, le=10)
    retry_delay: float = Field(default=1, ge=0, le=60)
    enabled: bool = True
    tool_name_prefix: bool = True
    tool_whitelist: list[str] | None = None
    tool_blacklist: list[str] | None = None


class MCPServerUpdate(MCPServerPayload):
    name: str | None = None
    description: str | None = None
    transport: str | None = None
    endpoint: str | None = None
    command: str | None = None
    working_directory: str | None = None
    timeout_seconds: int | None = Field(default=None, ge=1, le=600)
    retry_count: int | None = Field(default=None, ge=1, le=10)
    retry_delay: float | None = Field(default=None, ge=0, le=60)
    enabled: bool | None = None
    tool_name_prefix: bool | None = None


class ToolAuthorization(BaseModel):
    enabled: bool


async def _actor(request: Request, permission: str) -> str:
    """独立鉴权，避免依赖当前关闭的全局 AuthMiddleware。"""
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer ") or not authorization[7:].strip():
        raise HTTPException(status_code=401, detail="未提供认证凭证")
    payload = verify_token(authorization[7:].strip())
    actor_id = str((payload or {}).get("user_id") or "").strip()
    if not actor_id:
        raise HTTPException(status_code=401, detail="Token 无效或缺少用户主体")
    user = await asyncio.to_thread(find_user_by_id, actor_id)
    if not user or str(user.get("status", "0")) != "1":
        raise HTTPException(status_code=401, detail="用户不存在或已停用")
    permissions = await load_permissions(actor_id)
    if "*" not in permissions and permission not in permissions:
        raise HTTPException(status_code=403, detail="没有执行 MCP 管理操作的权限")
    return actor_id


def _actor_ip(request: Request) -> str:
    return request.client.host if request.client else ""


async def _require_stdio_permission(request: Request, server_id: str) -> None:
    server = await asyncio.to_thread(service.get_server, server_id)
    if not server:
        raise HTTPException(status_code=404, detail="MCP 服务不存在")
    if server.get("transport") == "stdio":
        await _actor(request, "mcp:stdio")


def _error(exc: Exception) -> HTTPException:
    if isinstance(exc, LookupError):
        return HTTPException(status_code=404, detail="MCP 资源不存在")
    if isinstance(exc, service.MCPManagementError | ValueError):
        return HTTPException(status_code=422, detail=str(exc))
    return HTTPException(status_code=500, detail="MCP 操作失败，请查看审计记录")


@router.get("/summary")
async def summary(request: Request):
    await _actor(request, "mcp:view")
    return {"code": 200, "data": await asyncio.to_thread(service.get_summary)}


@router.get("/servers")
async def list_servers(request: Request):
    await _actor(request, "mcp:view")
    return {"code": 200, "data": await asyncio.to_thread(service.list_servers)}


@router.post("/servers", status_code=201)
async def create_server(payload: MCPServerPayload, request: Request):
    actor_id = await _actor(request, "mcp:edit")
    if payload.transport == "stdio":
        await _actor(request, "mcp:stdio")
    try:
        data = await asyncio.to_thread(service.create_server, payload.model_dump(), actor_id, _actor_ip(request))
        return {"code": 201, "data": data}
    except Exception as exc:
        raise _error(exc) from exc


@router.get("/servers/{server_id}")
async def get_server(server_id: str, request: Request):
    await _actor(request, "mcp:view")
    row = await asyncio.to_thread(service.get_server, server_id)
    if not row:
        raise HTTPException(status_code=404, detail="MCP 服务不存在")
    return {"code": 200, "data": row}


@router.put("/servers/{server_id}")
async def update_server(server_id: str, payload: MCPServerUpdate, request: Request):
    actor_id = await _actor(request, "mcp:edit")
    if payload.transport == "stdio":
        await _actor(request, "mcp:stdio")
    await _require_stdio_permission(request, server_id)
    try:
        data = await asyncio.to_thread(
            service.update_server, server_id, payload.model_dump(exclude_unset=True), actor_id, _actor_ip(request)
        )
        return {"code": 200, "data": data}
    except Exception as exc:
        raise _error(exc) from exc


@router.delete("/servers/{server_id}", status_code=204)
async def delete_server(server_id: str, request: Request):
    actor_id = await _actor(request, "mcp:edit")
    await _require_stdio_permission(request, server_id)
    try:
        await asyncio.to_thread(service.delete_server, server_id, actor_id, _actor_ip(request))
    except Exception as exc:
        raise _error(exc) from exc


@router.post("/servers/{server_id}/test")
async def test_server(server_id: str, request: Request):
    actor_id = await _actor(request, "mcp:edit")
    await _require_stdio_permission(request, server_id)
    try:
        return {"code": 200, "data": await service.test_connection(server_id, actor_id, _actor_ip(request))}
    except Exception as exc:
        raise _error(exc) from exc


@router.post("/servers/{server_id}/discover")
async def discover_server_tools(server_id: str, request: Request):
    actor_id = await _actor(request, "mcp:edit")
    await _require_stdio_permission(request, server_id)
    try:
        return {"code": 200, "data": await service.discover_tools(server_id, actor_id, _actor_ip(request))}
    except Exception as exc:
        raise _error(exc) from exc


@router.get("/servers/{server_id}/tools")
async def list_server_tools(server_id: str, request: Request):
    await _actor(request, "mcp:view")
    try:
        return {"code": 200, "data": await asyncio.to_thread(service.list_tools, server_id)}
    except Exception as exc:
        raise _error(exc) from exc


@router.put("/servers/{server_id}/tools/{tool_id}")
async def authorize_tool(server_id: str, tool_id: str, payload: ToolAuthorization, request: Request):
    actor_id = await _actor(request, "mcp:edit")
    await _require_stdio_permission(request, server_id)
    try:
        await asyncio.to_thread(
            service.set_tool_enabled, server_id, tool_id, payload.enabled, actor_id, _actor_ip(request)
        )
        return {"code": 200, "data": {"id": tool_id, "enabled": payload.enabled}}
    except Exception as exc:
        raise _error(exc) from exc


@router.get("/servers/{server_id}/audit")
async def audit_log(server_id: str, request: Request, limit: int = Query(default=100, ge=1, le=200)):
    await _actor(request, "mcp:view")
    try:
        return {"code": 200, "data": await asyncio.to_thread(service.list_audit, server_id, limit)}
    except Exception as exc:
        raise _error(exc) from exc
