"""
用户认证数据访问层
=================
ontol_sys_user / ontol_sys_role / ontol_sys_permission 等表的同步读取。

所有数据库操作通过 DatabaseDriver 抽象接口执行。
"""

from typing import Optional

from infrastructure.db.db_driver import get_sys_driver


def _db():
    """获取全局后端实例。"""
    return get_sys_driver()


def find_user_by_username(username: str) -> Optional[dict]:
    """按用户名查用户（含密码哈希、状态等）。"""
    return _db().fetchone_sync(
        "SELECT * FROM ontol_sys_user WHERE name=? AND delete_flag='0'",
        (username,),
    )


def find_user_by_id(user_id: str) -> Optional[dict]:
    """按 ID 查用户。"""
    return _db().fetchone_sync(
        "SELECT * FROM ontol_sys_user WHERE id=? AND delete_flag='0'",
        (user_id,),
    )


def find_runtime_actor_by_id(user_id: str) -> Optional[dict]:
    """读取日志所需的登录名和主部门，部门未绑定时允许为空。"""
    return _db().fetchone_sync(
        "SELECT u.name AS login_user, "
        "COALESCE((SELECT d.name FROM ontol_sys_user_dept ud "
        "JOIN ontol_sys_dept d ON d.id=ud.org_id AND d.delete_flag='0' "
        "WHERE ud.user_id=u.id AND ud.delete_flag='0' "
        "ORDER BY ud.is_primary DESC, ud.id LIMIT 1), "
        "(SELECT d.name FROM ontol_sys_dept d WHERE d.id=u.org_id AND d.delete_flag='0')) AS org_department "
        "FROM ontol_sys_user u WHERE u.id=? AND u.delete_flag='0' AND u.status='1'",
        (user_id,),
    )


def get_user_role_ids(user_id: str) -> list[str]:
    """获取用户绑定的所有角色 ID。"""
    rows = _db().fetchall_sync(
        "SELECT role_id FROM ontol_sys_user_role WHERE user_id=? AND delete_flag='0'",
        (user_id,),
    )
    return [r["role_id"] for r in rows]


def get_role_permission_codes(role_ids: list[str]) -> list[str]:
    """批量获取角色的权限 code 列表（去重）。"""
    if not role_ids:
        return []
    placeholders = ",".join(["?"] * len(role_ids))
    rows = _db().fetchall_sync(
        f"SELECT DISTINCT p.code FROM ontol_sys_permission p "
        f"INNER JOIN ontol_sys_role_permission rp ON p.id=rp.permission_id "
        f"WHERE rp.role_id IN ({placeholders}) "
        f"AND p.delete_flag='0' AND rp.delete_flag='0'",
        tuple(role_ids),
    )
    return [r["code"] for r in rows]


def get_user_role_codes(user_id: str) -> list[str]:
    """获取用户绑定的所有角色 code。"""
    role_ids = get_user_role_ids(user_id)
    if not role_ids:
        return []
    placeholders = ",".join(["?"] * len(role_ids))
    rows = _db().fetchall_sync(
        f"SELECT code FROM ontol_sys_role WHERE id IN ({placeholders}) AND delete_flag='0'",
        tuple(role_ids),
    )
    return [r["code"] for r in rows]


def get_user_permission_codes(user_id: str) -> list[str]:
    """获取用户的所有权限 code（通过角色间接获取，去重）。"""
    role_ids = get_user_role_ids(user_id)
    return get_role_permission_codes(role_ids)


def update_user_password(user_id: str, new_password_hash: str) -> bool:
    """更新用户密码。"""
    _db().execute_sync(
        "UPDATE ontol_sys_user SET password=?, update_time=datetime('now') WHERE id=?",
        (new_password_hash, user_id),
    )
    return True


def get_nav_menus() -> list[dict]:
    """查询所有菜单（含子级，按 sort_order 排序），供前端构建导航树。"""
    return _db().fetchall_sync(
        "SELECT id, name, path, parent_id, sort_order, icon, menu_type "
        "FROM ontol_sys_menu WHERE delete_flag='0' "
        "ORDER BY sort_order, id"
    )


def get_user_dept_ids(user_id: str) -> list[dict]:
    """获取用户绑定的组织 ID 列表。"""
    return _db().fetchall_sync(
        "SELECT org_id, is_primary FROM ontol_sys_user_dept "
        "WHERE user_id=? AND delete_flag='0'",
        (user_id,),
    )
