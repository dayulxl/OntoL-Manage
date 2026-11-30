"""
系统管理 API 路由
================
RBAC 体系 REST API：认证、用户、角色、权限、菜单、组织、角色组、日志。

路由层只做参数解析 + 调用业务层 + 格式化 HTTP 响应。
"""

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from business.security.auth_service import load_permissions
from gateway.middleware.auth import get_active_request_identity

router = APIRouter(tags=["System"])


# ═══════════════════════════════════════════════════════════════════════════════
# 通用 Pydantic 模型
# ═══════════════════════════════════════════════════════════════════════════════

class IdsBody(BaseModel):
    """批量 ID 请求体（分配角色/权限/菜单/部门/场景等）。"""
    ids: list[str] = Field(default_factory=list, description="ID 列表")


class RoleIdsBody(BaseModel):
    role_ids: list[str] = Field(default_factory=list)


class PermIdsBody(BaseModel):
    permission_ids: list[str] = Field(default_factory=list)


class MenuIdsBody(BaseModel):
    menu_ids: list[str] = Field(default_factory=list)


class SceneIdsBody(BaseModel):
    scene_ids: list[str] = Field(default_factory=list)


class DeptIdsBody(BaseModel):
    dept_ids: list[str] = Field(default_factory=list)
    primary_dept_id: str = Field(default="", description="主部门 ID")


# ═══════════════════════════════════════════════════════════════════════════════
# 菜单 (保留原有 + 扩展 CRUD)
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/sys/menus")
async def list_menus(keyword: str = Query(default=""), page: int = Query(default=0, ge=0),
                     page_size: int = Query(default=200, ge=1, le=500)):
    """获取菜单列表（分页+搜索）。"""
    from business.security.sys_service import list_menus as _svc
    return {"code": 200, "data": _svc(keyword=keyword, page=page, page_size=page_size)}


@router.get("/sys/menus/tree")
async def menu_tree():
    """获取菜单树结构。"""
    from business.security.sys_service import get_menu_tree as _svc
    return {"code": 200, "data": _svc()}


@router.post("/sys/menus")
async def create_menu(body: dict):
    """创建菜单。"""
    from business.security.sys_service import create_menu as _svc
    try:
        return {"code": 200, "data": _svc(body)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/sys/menus/{menu_id}")
async def update_menu(menu_id: str, body: dict):
    """更新菜单。"""
    from business.security.sys_service import update_menu as _svc
    try:
        return {"code": 200, "data": _svc(menu_id, body)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/sys/menus/{menu_id}")
async def delete_menu(menu_id: str):
    """删除菜单（软删除）。"""
    from business.security.sys_service import delete_menu as _svc
    try:
        _svc(menu_id)
        return {"code": 200, "data": {"msg": "删除成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# 认证 (保留原有)
# ═══════════════════════════════════════════════════════════════════════════════

class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50, description="用户名")
    password: str = Field(..., min_length=1, max_length=100, description="密码")


@router.post("/sys/auth/login")
async def login(body: LoginRequest, request: Request):
    """用户登录 — 校验用户名密码，返回 JWT token + 用户信息。"""
    from business.security.auth_service import authenticate as _authenticate
    from config.settings import get_settings

    result = _authenticate(body.username, body.password)
    if result is None:
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    response = JSONResponse({"code": 200, "data": result})
    response.set_cookie(
        key="ontol_access_token",
        value=result["token"],
        max_age=get_settings().jwt_expire_minutes * 60,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )
    return response


@router.post("/sys/auth/logout")
async def logout():
    """清除页面访问 Cookie；前端仍负责清理本地会话信息。"""
    response = JSONResponse({"code": 200, "data": {"msg": "退出成功"}})
    response.delete_cookie(key="ontol_access_token", path="/", httponly=True, samesite="lax")
    return response


@router.get("/sys/auth/check")
async def check_auth():
    """校验当前 Token 是否有效 — 由中间件做 JWT 验证，路由只返回用户信息。"""
    from gateway.middleware.auth import request_context

    ctx = request_context.get()
    user_id = ctx.get("user_id", "")
    if not user_id or user_id == "anonymous":
        raise HTTPException(status_code=401, detail="未登录或 Token 已失效")

    return {
        "code": 200,
        "data": {
            "user_id": user_id,
            "username": ctx.get("username", ""),
            "permissions": ctx.get("permissions", []),
        },
    }


class ChangePwdRequest(BaseModel):
    old_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=1, max_length=100)


@router.put("/sys/auth/password")
async def change_password(body: ChangePwdRequest):
    """修改当前用户密码 — 路由只做参数解析 + 调用 service + 异常转 HTTP。"""
    from gateway.middleware.auth import request_context
    from business.security.auth_service import change_password as _change

    ctx = request_context.get()
    user_id = ctx.get("user_id", "")
    if not user_id or user_id == "anonymous":
        raise HTTPException(status_code=401, detail="未登录")

    try:
        _change(user_id, body.old_password, body.new_password)
        return {"code": 200, "data": {"msg": "密码修改成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# 用户管理
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/sys/users")
async def list_users(keyword: str = Query(default=""), page: int = Query(default=0, ge=0),
                     page_size: int = Query(default=20, ge=1, le=500)):
    """获取用户列表（分页+搜索）。"""
    from business.security.sys_service import list_users as _svc
    return {"code": 200, "data": _svc(keyword=keyword, page=page, page_size=page_size)}


@router.get("/sys/users/{user_id}")
async def get_user(user_id: str):
    """获取用户详情（含角色和部门）。"""
    from business.security.sys_service import get_user as _svc
    try:
        return {"code": 200, "data": _svc(user_id)}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/sys/users")
async def create_user(body: dict):
    """创建用户。"""
    from business.security.sys_service import create_user as _svc
    try:
        return {"code": 200, "data": _svc(body)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/sys/users/{user_id}")
async def update_user(user_id: str, body: dict, request: Request):
    """更新用户信息。修改 current_project 时自动签发新 JWT。"""
    from business.security.sys_service import update_user as _svc
    actor = await get_active_request_identity(request)
    if not actor:
        raise HTTPException(status_code=401, detail="未登录或账号已停用")
    actor_id = str(actor["user_id"])
    permissions = await load_permissions(actor_id, fresh=True)
    is_admin = "*" in permissions
    is_self = actor_id == user_id
    if is_self and not is_admin and not set(body).issubset({"theme", "lang", "current_project"}):
        raise HTTPException(status_code=403, detail="只能修改自己的偏好和当前项目")
    if not is_self and not is_admin:
        if "user:edit" not in permissions or not set(body).issubset({"name", "code", "email", "phone", "lang", "theme"}):
            raise HTTPException(status_code=403, detail="没有修改该用户的权限")
    try:
        result = _svc(user_id, body)
        resp = {"code": 200, "data": result}
        if is_self and "current_project" in body:
            from business.security.auth_service import create_token as _create_token
            resp["token"] = _create_token(user_id, result.get("name", ""), body["current_project"])
            response = JSONResponse(resp)
            from config.settings import get_settings
            response.set_cookie(
                key="ontol_access_token", value=resp["token"],
                max_age=get_settings().jwt_expire_minutes * 60,
                httponly=True, samesite="lax", secure=request.url.scheme == "https", path="/",
            )
            return response
        return resp
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/sys/users/{user_id}")
async def delete_user(user_id: str):
    """删除用户（软删除）。"""
    from business.security.sys_service import delete_user as _svc
    try:
        _svc(user_id)
        return {"code": 200, "data": {"msg": "删除成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/sys/users/{user_id}/roles")
async def assign_user_roles(user_id: str, body: RoleIdsBody):
    """为用户分配角色。"""
    from business.security.sys_service import assign_user_roles as _svc
    try:
        _svc(user_id, body.role_ids)
        return {"code": 200, "data": {"msg": "角色分配成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sys/users/{user_id}/roles")
async def get_user_roles(user_id: str):
    """获取用户的角色列表。"""
    from business.security.sys_service import get_user_roles as _svc
    return {"code": 200, "data": _svc(user_id)}


@router.post("/sys/users/{user_id}/depts")
async def assign_user_depts(user_id: str, body: DeptIdsBody):
    """为用户分配部门。"""
    from business.security.sys_service import assign_user_depts as _svc
    try:
        _svc(user_id, body.dept_ids, body.primary_dept_id)
        return {"code": 200, "data": {"msg": "部门分配成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sys/users/{user_id}/depts")
async def get_user_depts(user_id: str):
    """获取用户的部门列表。"""
    from business.security.sys_service import get_user_depts as _svc
    return {"code": 200, "data": _svc(user_id)}


@router.put("/sys/users/{user_id}/password")
async def reset_user_password(user_id: str, body: dict):
    """重置用户密码。Body: {password: "new_password"}"""
    from business.security.sys_service import reset_user_password as _svc
    new_pwd = body.get("password", "")
    if not new_pwd:
        raise HTTPException(status_code=400, detail="密码不能为空")
    try:
        _svc(user_id, new_pwd)
        return {"code": 200, "data": {"msg": "密码重置成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# 角色管理
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/sys/roles")
async def list_roles(keyword: str = Query(default=""), page: int = Query(default=0, ge=0),
                     page_size: int = Query(default=50, ge=1, le=500)):
    """获取角色列表（分页+搜索）。"""
    from business.security.sys_service import list_roles as _svc
    return {"code": 200, "data": _svc(keyword=keyword, page=page, page_size=page_size)}


@router.get("/sys/roles/all")
async def all_roles():
    """获取所有启用角色（不分页，供下拉框使用）。"""
    from business.security.sys_service import get_all_roles as _svc
    return {"code": 200, "data": _svc()}


@router.get("/sys/roles/{role_id}")
async def get_role(role_id: str):
    """获取角色详情（含权限/菜单/场景）。"""
    from business.security.sys_service import get_role as _svc
    try:
        return {"code": 200, "data": _svc(role_id)}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/sys/roles")
async def create_role(body: dict):
    """创建角色。"""
    from business.security.sys_service import create_role as _svc
    try:
        return {"code": 200, "data": _svc(body)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/sys/roles/{role_id}")
async def update_role(role_id: str, body: dict):
    """更新角色。"""
    from business.security.sys_service import update_role as _svc
    try:
        return {"code": 200, "data": _svc(role_id, body)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/sys/roles/{role_id}")
async def delete_role(role_id: str):
    """删除角色（软删除）。系统预设角色不可删。"""
    from business.security.sys_service import delete_role as _svc
    try:
        _svc(role_id)
        return {"code": 200, "data": {"msg": "删除成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/sys/roles/{role_id}/permissions")
async def assign_role_permissions(role_id: str, body: PermIdsBody):
    """为角色分配权限。"""
    from business.security.sys_service import assign_role_permissions as _svc
    try:
        _svc(role_id, body.permission_ids)
        return {"code": 200, "data": {"msg": "权限分配成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sys/roles/{role_id}/permissions")
async def get_role_permissions(role_id: str):
    """获取角色的权限列表。"""
    from business.security.sys_service import get_role_permissions as _svc
    return {"code": 200, "data": _svc(role_id)}


@router.post("/sys/roles/{role_id}/menus")
async def assign_role_menus(role_id: str, body: MenuIdsBody):
    """为角色分配菜单。"""
    from business.security.sys_service import assign_role_menus as _svc
    try:
        _svc(role_id, body.menu_ids)
        return {"code": 200, "data": {"msg": "菜单分配成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sys/roles/{role_id}/menus")
async def get_role_menus(role_id: str):
    """获取角色的菜单列表。"""
    from business.security.sys_service import get_role_menus as _svc
    return {"code": 200, "data": _svc(role_id)}


@router.post("/sys/roles/{role_id}/scenes")
async def assign_role_scenes(role_id: str, body: SceneIdsBody):
    """为角色分配场景。"""
    from business.security.sys_service import assign_role_scenes as _svc
    try:
        _svc(role_id, body.scene_ids)
        return {"code": 200, "data": {"msg": "场景分配成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sys/roles/{role_id}/scenes")
async def get_role_scenes(role_id: str):
    """获取角色的场景列表。"""
    from business.security.sys_service import get_role_scenes as _svc
    return {"code": 200, "data": _svc(role_id)}


# ═══════════════════════════════════════════════════════════════════════════════
# 权限管理
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/sys/permissions")
async def list_permissions(keyword: str = Query(default=""), module: str = Query(default=""),
                           page: int = Query(default=0, ge=0),
                           page_size: int = Query(default=50, ge=1, le=500)):
    """获取权限列表（分页+搜索+按模块筛选）。"""
    from business.security.sys_service import list_permissions as _svc
    return {"code": 200, "data": _svc(keyword=keyword, module=module, page=page, page_size=page_size)}


@router.get("/sys/permissions/all")
async def all_permissions():
    """获取所有权限（不分页，供分配弹窗使用）。"""
    from business.security.sys_service import get_all_permissions_flat as _svc
    return {"code": 200, "data": _svc()}


@router.get("/sys/permissions/{perm_id}")
async def get_permission(perm_id: str):
    """获取权限详情。"""
    from business.security.sys_service import get_permission as _svc
    try:
        return {"code": 200, "data": _svc(perm_id)}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/sys/permissions")
async def create_permission(body: dict):
    """创建权限。"""
    from business.security.sys_service import create_permission as _svc
    try:
        return {"code": 200, "data": _svc(body)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/sys/permissions/{perm_id}")
async def update_permission(perm_id: str, body: dict):
    """更新权限。"""
    from business.security.sys_service import update_permission as _svc
    try:
        return {"code": 200, "data": _svc(perm_id, body)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/sys/permissions/{perm_id}")
async def delete_permission(perm_id: str):
    """删除权限（软删除）。系统预设权限不可删。"""
    from business.security.sys_service import delete_permission as _svc
    try:
        _svc(perm_id)
        return {"code": 200, "data": {"msg": "删除成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# 部门管理
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/sys/depts")
async def list_depts(keyword: str = Query(default=""), page: int = Query(default=0, ge=0),
                     page_size: int = Query(default=100, ge=1, le=500)):
    """获取部门列表（分页+搜索）。"""
    from business.security.sys_service import list_depts as _svc
    return {"code": 200, "data": _svc(keyword=keyword, page=page, page_size=page_size)}


@router.get("/sys/depts/tree")
async def dept_tree():
    """获取部门树结构。"""
    from business.security.sys_service import get_dept_tree as _svc
    return {"code": 200, "data": _svc()}


@router.get("/sys/depts/all")
async def all_depts():
    """获取所有部门（不分页，供下拉框使用）。"""
    from business.security.sys_service import get_all_depts_flat as _svc
    return {"code": 200, "data": _svc()}


@router.get("/sys/depts/{dept_id}")
async def get_dept(dept_id: str):
    """获取部门详情。"""
    from business.security.sys_service import get_dept as _svc
    try:
        return {"code": 200, "data": _svc(dept_id)}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/sys/depts")
async def create_dept(body: dict):
    """创建部门。"""
    from business.security.sys_service import create_dept as _svc
    try:
        return {"code": 200, "data": _svc(body)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/sys/depts/{dept_id}")
async def update_dept(dept_id: str, body: dict):
    """更新部门。"""
    from business.security.sys_service import update_dept as _svc
    try:
        return {"code": 200, "data": _svc(dept_id, body)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/sys/depts/{dept_id}")
async def delete_dept(dept_id: str):
    """删除部门（软删除）。有子部门时不可删。"""
    from business.security.sys_service import delete_dept as _svc
    try:
        _svc(dept_id)
        return {"code": 200, "data": {"msg": "删除成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# 角色组管理
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/sys/role-groups")
async def list_role_groups(keyword: str = Query(default=""), page: int = Query(default=0, ge=0),
                           page_size: int = Query(default=20, ge=1, le=500)):
    """获取角色组列表（分页+搜索）。"""
    from business.security.sys_service import list_role_groups as _svc
    return {"code": 200, "data": _svc(keyword=keyword, page=page, page_size=page_size)}


@router.get("/sys/role-groups/{group_id}")
async def get_role_group(group_id: str):
    """获取角色组详情（含绑定的角色）。"""
    from business.security.sys_service import get_role_group as _svc
    try:
        return {"code": 200, "data": _svc(group_id)}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/sys/role-groups")
async def create_role_group(body: dict):
    """创建角色组。"""
    from business.security.sys_service import create_role_group as _svc
    try:
        return {"code": 200, "data": _svc(body)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/sys/role-groups/{group_id}")
async def update_role_group(group_id: str, body: dict):
    """更新角色组。"""
    from business.security.sys_service import update_role_group as _svc
    try:
        return {"code": 200, "data": _svc(group_id, body)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/sys/role-groups/{group_id}")
async def delete_role_group(group_id: str):
    """删除角色组（软删除）。"""
    from business.security.sys_service import delete_role_group as _svc
    try:
        _svc(group_id)
        return {"code": 200, "data": {"msg": "删除成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/sys/role-groups/{group_id}/roles")
async def assign_role_group_roles(group_id: str, body: RoleIdsBody):
    """为角色组分配角色。"""
    from business.security.sys_service import assign_role_group_roles as _svc
    try:
        _svc(group_id, body.role_ids)
        return {"code": 200, "data": {"msg": "角色分配成功"}}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sys/role-groups/{group_id}/roles")
async def get_role_group_roles(group_id: str):
    """获取角色组的角色列表。"""
    from business.security.sys_service import get_role_group_roles as _svc
    return {"code": 200, "data": _svc(group_id)}


# ═══════════════════════════════════════════════════════════════════════════════
# 日志 (只读)
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/sys/oper-logs")
async def list_oper_logs(keyword: str = Query(default=""), module: str = Query(default=""),
                         status: str = Query(default=""),
                         page: int = Query(default=0, ge=0),
                         page_size: int = Query(default=20, ge=1, le=500)):
    """获取操作日志列表（分页+筛选）。"""
    from business.security.sys_service import list_oper_logs as _svc
    return {"code": 200, "data": _svc(keyword=keyword, module=module, status=status,
                                       page=page, page_size=page_size)}


@router.get("/sys/login-logs")
async def list_login_logs(keyword: str = Query(default=""), status: str = Query(default=""),
                          page: int = Query(default=0, ge=0),
                          page_size: int = Query(default=20, ge=1, le=500)):
    """获取登录日志列表（分页+筛选）。"""
    from business.security.sys_service import list_login_logs as _svc
    return {"code": 200, "data": _svc(keyword=keyword, status=status,
                                       page=page, page_size=page_size)}


# ═══════════════════════════════════════════════════════════════════════════════
# 辅助接口 (供下拉框/分配弹窗使用)
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/sys/scenes/all")
async def all_scenes():
    """获取所有场景（不分页，供分配弹窗使用）。"""
    from business.security.sys_service import get_all_scenes_flat as _svc
    return {"code": 200, "data": _svc()}


@router.get("/sys/permissions/my")
async def my_permissions():
    """获取当前用户的权限列表。"""
    from gateway.middleware.auth import request_context
    ctx = request_context.get()
    return {"code": 200, "data": ctx.get("permissions", [])}


# ═══════════════════════════════════════════════════════════════
# 国际化 (i18n)
# ═══════════════════════════════════════════════════════════════

@router.get("/sys/i18n/{locale}")
async def get_i18n_vocab(locale: str):
    """获取指定语言的完整词汇表。

    locale: zh_CN | en_US（默认 zh_CN）
    """
    from business.i18n import get_vocab
    return {"code": 200, "data": get_vocab(locale)}


@router.get("/sys/i18n/{locale}/{key}")
async def translate_i18n(locale: str, key: str):
    """翻译单个 key。

    locale: zh_CN | en_US
    key: 词汇 key，如 'save'
    """
    from business.i18n import translate
    return {"code": 200, "data": {"key": key, "value": translate(key, locale)}}


@router.get("/sys/i18n")
async def list_i18n_locales():
    """获取可用的语言列表。"""
    from business.i18n import available_locales, default_locale
    return {"code": 200, "data": {"locales": available_locales(), "default": default_locale()}}
