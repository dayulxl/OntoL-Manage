"""
系统管理业务服务层
=================
用户/角色/权限/菜单/部门/角色组/日志 的业务逻辑。
调 repo 取数据 → 纯 Python 变换 → 返回 dict。
不做 HTTP 处理，不写 SQL。
"""

from typing import Optional

from business.security.auth_service import hash_password as _hash_pwd
from infrastructure.db import sys_repo as _repo


# ═══════════════════════════════════════════════════════════════════════════════
# 用户
# ═══════════════════════════════════════════════════════════════════════════════

def _public_user(user: dict) -> dict:
    return {key: value for key, value in user.items() if key != "password"}


def list_users(keyword: str = "", page: int = 1, page_size: int = 20) -> dict:
    offset = page * page_size  # page 从 0 开始（Grid.js 原生约定）
    rows = _repo.list_users(keyword=keyword, limit=page_size, offset=offset)
    total = _repo.count_users(keyword=keyword)
    return {"rows": [_public_user(row) for row in rows], "total": total, "page": page, "page_size": page_size}


def get_user(user_id: str) -> dict:
    user = _repo.get_user(user_id)
    if not user:
        raise ValueError(f"用户不存在: {user_id}")
    # 附带角色和部门
    user["roles"] = _repo.get_user_roles(user_id)
    user["depts"] = _repo.get_user_depts(user_id)
    return _public_user(user)


def create_user(data: dict) -> dict:
    data.setdefault("theme", "01")
    # 密码哈希
    if data.get("password"):
        data["password"] = _hash_pwd(data["password"])
    return _public_user(_repo.create_user(data))


def update_user(user_id: str, data: dict) -> dict:
    existing = _repo.get_user(user_id)
    if not existing:
        raise ValueError(f"用户不存在: {user_id}")
    # 如果传了新密码则哈希，否则保留原密码
    if data.get("password"):
        data["password"] = _hash_pwd(data["password"])
    else:
        data.pop("password", None)
    result = _repo.update_user(user_id, data)
    if not result:
        raise ValueError(f"更新用户失败: {user_id}")
    # 切换项目 → 清空数据源内存缓存，传入新项目 ID
    if "current_project" in data:
        from infrastructure.db.current_project_datainfo import invalidate
        invalidate(data["current_project"])
    return _public_user(result)


def delete_user(user_id: str) -> bool:
    existing = _repo.get_user(user_id)
    if not existing:
        raise ValueError(f"用户不存在: {user_id}")
    if existing.get("is_system") == "1":
        raise ValueError("系统预设用户不可删除")
    return _repo.delete_user(user_id)


def assign_user_roles(user_id: str, role_ids: list[str]) -> None:
    existing = _repo.get_user(user_id)
    if not existing:
        raise ValueError(f"用户不存在: {user_id}")
    _repo.set_user_roles(user_id, role_ids)


def get_user_roles(user_id: str) -> list[dict]:
    return _repo.get_user_roles(user_id)


def assign_user_depts(user_id: str, dept_ids: list[str], primary_dept_id: str = "") -> None:
    existing = _repo.get_user(user_id)
    if not existing:
        raise ValueError(f"用户不存在: {user_id}")
    _repo.set_user_depts(user_id, dept_ids, primary_dept_id)


def get_user_depts(user_id: str) -> list[dict]:
    return _repo.get_user_depts(user_id)


def reset_user_password(user_id: str, new_password: str) -> None:
    existing = _repo.get_user(user_id)
    if not existing:
        raise ValueError(f"用户不存在: {user_id}")
    hashed = _hash_pwd(new_password)
    _repo.update_user(user_id, {"password": hashed})


# ═══════════════════════════════════════════════════════════════════════════════
# 角色
# ═══════════════════════════════════════════════════════════════════════════════

def list_roles(keyword: str = "", page: int = 1, page_size: int = 20) -> dict:
    offset = page * page_size  # page 从 0 开始（Grid.js 原生约定）
    rows = _repo.list_roles(keyword=keyword, limit=page_size, offset=offset)
    total = _repo.count_roles(keyword=keyword)
    return {"rows": rows, "total": total, "page": page, "page_size": page_size}


def get_role(role_id: str) -> dict:
    role = _repo.get_role(role_id)
    if not role:
        raise ValueError(f"角色不存在: {role_id}")
    role["permissions"] = _repo.get_role_permissions(role_id)
    role["menus"] = _repo.get_role_menus(role_id)
    role["scenes"] = _repo.get_role_scenes(role_id)
    return role


def create_role(data: dict) -> dict:
    # code 唯一性校验
    code = data.get("code", "")
    if code:
        existing = _repo.list_roles(keyword="")
        for r in existing:
            if r.get("code") == code:
                raise ValueError(f"角色编码已存在: {code}")
    return _repo.create_role(data)


def update_role(role_id: str, data: dict) -> dict:
    existing = _repo.get_role(role_id)
    if not existing:
        raise ValueError(f"角色不存在: {role_id}")
    if existing.get("is_system") == "1":
        # 系统预设角色不可修改 code
        data.pop("code", None)
    result = _repo.update_role(role_id, data)
    if not result:
        raise ValueError(f"更新角色失败: {role_id}")
    return result


def delete_role(role_id: str) -> bool:
    existing = _repo.get_role(role_id)
    if not existing:
        raise ValueError(f"角色不存在: {role_id}")
    if existing.get("is_system") == "1":
        raise ValueError("系统预设角色不可删除")
    return _repo.delete_role(role_id)


def assign_role_permissions(role_id: str, perm_ids: list[str]) -> None:
    existing = _repo.get_role(role_id)
    if not existing:
        raise ValueError(f"角色不存在: {role_id}")
    _repo.set_role_permissions(role_id, perm_ids)


def get_role_permissions(role_id: str) -> list[dict]:
    return _repo.get_role_permissions(role_id)


def assign_role_menus(role_id: str, menu_ids: list[str]) -> None:
    existing = _repo.get_role(role_id)
    if not existing:
        raise ValueError(f"角色不存在: {role_id}")
    _repo.set_role_menus(role_id, menu_ids)


def get_role_menus(role_id: str) -> list[dict]:
    return _repo.get_role_menus(role_id)


def assign_role_scenes(role_id: str, scene_ids: list[str]) -> None:
    existing = _repo.get_role(role_id)
    if not existing:
        raise ValueError(f"角色不存在: {role_id}")
    _repo.set_role_scenes(role_id, scene_ids)


def get_role_scenes(role_id: str) -> list[dict]:
    return _repo.get_role_scenes(role_id)


# ═══════════════════════════════════════════════════════════════════════════════
# 权限
# ═══════════════════════════════════════════════════════════════════════════════

def list_permissions(keyword: str = "", module: str = "", page: int = 1, page_size: int = 20) -> dict:
    offset = page * page_size  # page 从 0 开始（Grid.js 原生约定）
    rows = _repo.list_permissions(keyword=keyword, module=module, limit=page_size, offset=offset)
    total = _repo.count_permissions(keyword=keyword, module=module)
    return {"rows": rows, "total": total, "page": page, "page_size": page_size}


def get_permission(perm_id: str) -> dict:
    perm = _repo.get_permission(perm_id)
    if not perm:
        raise ValueError(f"权限不存在: {perm_id}")
    return perm


def create_permission(data: dict) -> dict:
    code = data.get("code", "")
    if code:
        existing = _repo.list_permissions()
        for p in existing:
            if p.get("code") == code:
                raise ValueError(f"权限编码已存在: {code}")
    return _repo.create_permission(data)


def update_permission(perm_id: str, data: dict) -> dict:
    existing = _repo.get_permission(perm_id)
    if not existing:
        raise ValueError(f"权限不存在: {perm_id}")
    if existing.get("is_system") == "1":
        data.pop("code", None)
    result = _repo.update_permission(perm_id, data)
    if not result:
        raise ValueError(f"更新权限失败: {perm_id}")
    return result


def delete_permission(perm_id: str) -> bool:
    existing = _repo.get_permission(perm_id)
    if not existing:
        raise ValueError(f"权限不存在: {perm_id}")
    if existing.get("is_system") == "1":
        raise ValueError("系统预设权限不可删除")
    return _repo.delete_permission(perm_id)


# ═══════════════════════════════════════════════════════════════════════════════
# 菜单
# ═══════════════════════════════════════════════════════════════════════════════

def list_menus(keyword: str = "", page: int = 1, page_size: int = 50) -> dict:
    offset = page * page_size  # page 从 0 开始（Grid.js 原生约定）
    rows = _repo.list_menus(keyword=keyword, limit=page_size, offset=offset)
    total = _repo.count_menus(keyword=keyword)
    return {"rows": rows, "total": total, "page": page, "page_size": page_size}


def get_menu_tree() -> list[dict]:
    """构建菜单树。"""
    all_menus = _repo.list_menus(limit=0)
    return _build_tree(all_menus, "0")


def _build_tree(items: list[dict], parent_id: str) -> list[dict]:
    children = [m for m in items if str(m.get("parent_id", "0")) == str(parent_id)]
    children.sort(key=lambda x: x.get("sort_order", 0))
    result = []
    for m in children:
        node = dict(m)
        node["children"] = _build_tree(items, m["id"])
        result.append(node)
    return result


def get_menu(menu_id: str) -> dict:
    menu = _repo.get_menu(menu_id)
    if not menu:
        raise ValueError(f"菜单不存在: {menu_id}")
    return menu


def create_menu(data: dict) -> dict:
    return _repo.create_menu(data)


def update_menu(menu_id: str, data: dict) -> dict:
    existing = _repo.get_menu(menu_id)
    if not existing:
        raise ValueError(f"菜单不存在: {menu_id}")
    result = _repo.update_menu(menu_id, data)
    if not result:
        raise ValueError(f"更新菜单失败: {menu_id}")
    return result


def delete_menu(menu_id: str) -> bool:
    existing = _repo.get_menu(menu_id)
    if not existing:
        raise ValueError(f"菜单不存在: {menu_id}")
    if existing.get("is_system") == "1":
        raise ValueError("系统预设菜单不可删除")
    # 检查子菜单
    children = [m for m in _repo.list_menus(limit=0) if str(m.get("parent_id", "")) == menu_id]
    if children:
        raise ValueError(f"该菜单下有 {len(children)} 个子菜单，请先删除子菜单")
    return _repo.delete_menu(menu_id)


# ═══════════════════════════════════════════════════════════════════════════════
# 部门
# ═══════════════════════════════════════════════════════════════════════════════

def list_depts(keyword: str = "", page: int = 1, page_size: int = 50) -> dict:
    offset = page * page_size  # page 从 0 开始（Grid.js 原生约定）
    rows = _repo.list_depts(keyword=keyword, limit=page_size, offset=offset)
    total = _repo.count_depts(keyword=keyword)
    return {"rows": rows, "total": total, "page": page, "page_size": page_size}


def get_dept_tree() -> list[dict]:
    """构建部门树。"""
    all_depts = _repo.list_all_depts_flat()
    return _build_dept_tree(all_depts, "0")


def _build_dept_tree(items: list[dict], parent_id: str) -> list[dict]:
    children = [d for d in items if str(d.get("parent_id", "0")) == str(parent_id)]
    children.sort(key=lambda x: x.get("sort_order", 0))
    result = []
    for d in children:
        node = dict(d)
        node["children"] = _build_dept_tree(items, d["id"])
        result.append(node)
    return result


def get_dept(dept_id: str) -> dict:
    dept = _repo.get_dept(dept_id)
    if not dept:
        raise ValueError(f"部门不存在: {dept_id}")
    return dept


def create_dept(data: dict) -> dict:
    return _repo.create_dept(data)


def update_dept(dept_id: str, data: dict) -> dict:
    existing = _repo.get_dept(dept_id)
    if not existing:
        raise ValueError(f"部门不存在: {dept_id}")
    result = _repo.update_dept(dept_id, data)
    if not result:
        raise ValueError(f"更新部门失败: {dept_id}")
    return result


def delete_dept(dept_id: str) -> bool:
    existing = _repo.get_dept(dept_id)
    if not existing:
        raise ValueError(f"部门不存在: {dept_id}")
    if existing.get("is_system") == "1":
        raise ValueError("系统预设部门不可删除")
    # 检查子部门
    children = [d for d in _repo.list_all_depts_flat() if str(d.get("parent_id", "")) == dept_id]
    if children:
        raise ValueError(f"该部门下有 {len(children)} 个子部门，请先删除子部门")
    return _repo.delete_dept(dept_id)


# ═══════════════════════════════════════════════════════════════════════════════
# 角色组
# ═══════════════════════════════════════════════════════════════════════════════

def list_role_groups(keyword: str = "", page: int = 1, page_size: int = 20) -> dict:
    offset = page * page_size  # page 从 0 开始（Grid.js 原生约定）
    rows = _repo.list_role_groups(keyword=keyword, limit=page_size, offset=offset)
    total = _repo.count_role_groups(keyword=keyword)
    return {"rows": rows, "total": total, "page": page, "page_size": page_size}


def get_role_group(group_id: str) -> dict:
    group = _repo.get_role_group(group_id)
    if not group:
        raise ValueError(f"角色组不存在: {group_id}")
    group["roles"] = _repo.get_role_group_roles(group_id)
    return group


def create_role_group(data: dict) -> dict:
    return _repo.create_role_group(data)


def update_role_group(group_id: str, data: dict) -> dict:
    existing = _repo.get_role_group(group_id)
    if not existing:
        raise ValueError(f"角色组不存在: {group_id}")
    result = _repo.update_role_group(group_id, data)
    if not result:
        raise ValueError(f"更新角色组失败: {group_id}")
    return result


def delete_role_group(group_id: str) -> bool:
    existing = _repo.get_role_group(group_id)
    if not existing:
        raise ValueError(f"角色组不存在: {group_id}")
    if existing.get("is_system") == "1":
        raise ValueError("系统预设角色组不可删除")
    return _repo.delete_role_group(group_id)


def assign_role_group_roles(group_id: str, role_ids: list[str]) -> None:
    existing = _repo.get_role_group(group_id)
    if not existing:
        raise ValueError(f"角色组不存在: {group_id}")
    _repo.set_role_group_roles(group_id, role_ids)


def get_role_group_roles(group_id: str) -> list[dict]:
    return _repo.get_role_group_roles(group_id)


# ═══════════════════════════════════════════════════════════════════════════════
# 日志 (只读)
# ═══════════════════════════════════════════════════════════════════════════════

def list_oper_logs(keyword: str = "", module: str = "", status: str = "",
                   page: int = 1, page_size: int = 20) -> dict:
    offset = page * page_size  # page 从 0 开始（Grid.js 原生约定）
    rows = _repo.list_oper_logs(keyword=keyword, module=module, status=status,
                                limit=page_size, offset=offset)
    total = _repo.count_oper_logs(keyword=keyword, module=module, status=status)
    return {"rows": rows, "total": total, "page": page, "page_size": page_size}


def list_login_logs(keyword: str = "", status: str = "",
                    page: int = 1, page_size: int = 20) -> dict:
    offset = page * page_size  # page 从 0 开始（Grid.js 原生约定）
    rows = _repo.list_login_logs(keyword=keyword, status=status,
                                  limit=page_size, offset=offset)
    total = _repo.count_login_logs(keyword=keyword, status=status)
    return {"rows": rows, "total": total, "page": page, "page_size": page_size}


# ═══════════════════════════════════════════════════════════════════════════════
# 辅助查询 (供下拉框/分配弹窗使用)
# ═══════════════════════════════════════════════════════════════════════════════

def get_all_roles() -> list[dict]:
    return _repo.list_all_roles()


def get_all_permissions_flat() -> list[dict]:
    return _repo.list_all_permissions_flat()


def get_all_depts_flat() -> list[dict]:
    return _repo.list_all_depts_flat()


def get_all_scenes_flat() -> list[dict]:
    return _repo.list_all_scenes_flat()
