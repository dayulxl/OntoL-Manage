"""
鉴权中间件
--------
JWT Token 验证 → 权限加载(Redis缓存) → 注入请求上下文。

流程:
  1. 拦截请求，跳过白名单路径
  2. 从 Authorization: Bearer <token> 提取 JWT
  3. 调用 business/security/auth_service 验证签名+有效期
  4. 从 Token payload 解析 user_id
  5. 调用 auth_service.load_permissions() 获取权限 code 列表 (Redis 缓存)
  6. 注入 request_context (ContextVar)，供下游路由使用
  7. 验证失败 → 401 Unauthorized
"""

import asyncio
from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from business.security.auth_service import load_permissions, verify_token
from business.scene_chat_test.public_access import PUBLIC_SCENE_API_PATHS
from infrastructure.db.user_repo import find_runtime_actor_by_id, find_user_by_id

# 请求上下文变量 — 下游路由通过 request_context.get() 获取
request_context: ContextVar[dict] = ContextVar("request_context", default={})

# 白名单路径 — 不需要鉴权
_AUTH_WHITELIST = {
    "/health", "/ready",
    "/api/v1/health", "/api/v1/ready",
    "/login", "/static", "/favicon.ico",
    "/api/v1/sys/auth/login",
    "/api/v1/data-type-constants",
}

# 需要鉴权但不校验权限的路径前缀
_AUTH_REQUIRED_PREFIXES = (
    "/api/v1/",
)


def _is_whitelisted(path: str) -> bool:
    """检查路径是否在白名单中（无需 token）。"""
    if path in _AUTH_WHITELIST or path in PUBLIC_SCENE_API_PATHS:
        return True
    for prefix in ("/static/",):
        if path.startswith(prefix):
            return True
    return False


def _extract_token(request: Request) -> str | None:
    """从请求头提取 Bearer token。"""
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:]
    return None


def _can_access_management_api(path: str, method: str, user_id: str, permissions: list[str]) -> bool:
    allowed = set(permissions)
    admin = "*" in allowed
    admin_write_prefixes = (
        "/api/v1/alpine/", "/api/v1/datamanage/", "/api/v1/tasks",
        "/api/v1/task-flows/", "/api/v1/llm-configs", "/api/v1/llm-type-configs",
        "/api/v1/semantic-mappings", "/api/v1/semantic-mapping-types",
        "/api/v1/dictionary-types", "/api/v1/dictionary-relations",
    )
    if method not in {"GET", "HEAD", "OPTIONS"} and any(
        path == prefix.rstrip("/") or path.startswith(prefix) for prefix in admin_write_prefixes
    ):
        return admin
    if path.startswith("/api/v1/projects"):
        return method in {"GET", "HEAD"} or admin
    if not path.startswith("/api/v1/sys/"):
        return True

    suffix = path.removeprefix("/api/v1/sys/")
    if suffix.startswith("auth/") or suffix.startswith("i18n") or suffix == "permissions/my":
        return True
    if suffix.startswith("menus"):
        return method in {"GET", "HEAD"} or admin
    if suffix.startswith("users"):
        target = suffix.removeprefix("users/") if suffix.startswith("users/") else ""
        if method in {"GET", "HEAD"}:
            return admin or "user:edit" in allowed or target == user_id
        if method == "POST" and suffix == "users":
            return admin or "user:add" in allowed
        if method == "DELETE":
            return admin or "user:delete" in allowed
        if method == "PUT" and target and "/" not in target:
            return True  # update_user performs field-level and subject checks.
        return admin
    if suffix.startswith("roles"):
        return (method in {"GET", "HEAD"} and "role:view" in allowed) or admin
    if suffix.startswith("depts"):
        return (method in {"GET", "HEAD"} and "org:view" in allowed) or admin
    if suffix in {"oper-logs", "login-logs"}:
        return "log:view" in allowed or admin
    if suffix == "scenes/all":
        return "role:view" in allowed or admin
    return admin


async def get_active_request_identity(request: Request) -> dict | None:
    """返回当前有效登录主体，兼容 API Bearer Token 与页面登录 Cookie。

    独立受保护路由使用此函数，避免在全局鉴权中间件关闭时仅验证 JWT
    而放行已经停用或删除的账号。
    """
    token = _extract_token(request) or request.cookies.get("ontol_access_token", "")
    if not token:
        return None

    payload = verify_token(token)
    user_id = str((payload or {}).get("user_id") or "").strip()
    if not user_id:
        return None

    user = await asyncio.to_thread(find_user_by_id, user_id)
    if not user or str(user.get("status", "0")) != "1":
        return None
    return payload


async def get_runtime_log_actor(request: Request) -> tuple[str | None, str | None]:
    """只从有效的系统登录身份提取日志署名。"""
    try:
        identity = await get_active_request_identity(request)
        if not identity:
            return None, None
        actor = await asyncio.to_thread(find_runtime_actor_by_id, str(identity["user_id"]))
    except Exception:
        return None, None
    if not actor:
        return None, None
    return actor.get("login_user") or None, actor.get("org_department") or None


class AuthMiddleware(BaseHTTPMiddleware):
    """JWT 鉴权中间件。

    拦截每个 HTTP 请求：
    - 白名单路径 → 直接放行（user_id="anonymous"）
    - 无 token → 返回 401
    - token 无效/过期 → 返回 401
    - 验证通过 → 加载权限 → 注入 request_context
    """

    async def dispatch(self, request: Request, call_next):
        path = request.url.path

        # ── 白名单放行 ──
        if _is_whitelisted(path):
            ctx = {"trace_id": "-", "user_id": "anonymous", "permissions": []}
            token_id = request_context.set(ctx)
            try:
                return await call_next(request)
            finally:
                request_context.reset(token_id)

        # ── API 路径才强制鉴权，页面/静态资源放行 ──
        is_api = path.startswith("/api/")
        if not is_api:
            ctx = {"trace_id": "-", "user_id": "anonymous", "permissions": []}
            token_id = request_context.set(ctx)
            try:
                return await call_next(request)
            finally:
                request_context.reset(token_id)

        # ── 提取 Token ──
        token = _extract_token(request)
        if not token:
            return JSONResponse(
                {"detail": "未提供认证凭证", "code": 401},
                status_code=401,
            )

        # ── 验证 Token ──
        payload = verify_token(token)
        if not payload:
            return JSONResponse(
                {"detail": "Token 无效或已过期，请重新登录", "code": 401},
                status_code=401,
            )

        user_id = str(payload.get("user_id") or "")
        user = await asyncio.to_thread(find_user_by_id, user_id) if user_id else None
        if not user or str(user.get("status", "0")) != "1":
            return JSONResponse({"detail": "用户不存在或已停用", "code": 401}, status_code=401)
        username = payload["username"]
        current_project = payload.get("current_project", "")

        # ── 加载权限（Redis 缓存） ──
        try:
            permissions = await load_permissions(user_id, fresh=request.method not in {"GET", "HEAD", "OPTIONS"})
        except Exception:
            permissions = []  # 宽容降级：DB 不可用时给空权限

        if not _can_access_management_api(path, request.method, user_id, permissions):
            return JSONResponse({"detail": "没有执行该操作的权限", "code": 403}, status_code=403)

        # ── 注入上下文 ──
        ctx = {
            "trace_id": request.headers.get("X-Trace-ID", "-"),
            "user_id": user_id,
            "username": username,
            "current_project": current_project,
            "permissions": permissions,
        }
        token_id = request_context.set(ctx)

        # ── 同步当前项目 ID（供 getCurrent() 懒加载使用） ──
        if current_project:
            try:
                from infrastructure.db.current_project_datainfo import setCurrentProjectId
                setCurrentProjectId(current_project)
            except Exception:
                pass

        try:
            response = await call_next(request)
            response.headers["X-Trace-ID"] = ctx["trace_id"]
            return response
        finally:
            request_context.reset(token_id)
