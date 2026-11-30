"""
系统管理数据访问层
=================
ontol_sys_* 系列表的同步 CRUD 操作。
所有数据库操作通过 DatabaseDriver 抽象接口执行。

覆盖 14 张表：
  主表:   user / role / permission / menu / dept / role_group / oper_log / login_log
  关联表: user_role / role_permission / role_menu / role_scene / role_group_relation / user_dept
"""
from datetime import datetime
from typing import Optional

from infrastructure.db.db_driver import get_sys_driver


def _db():
    """获取全局后端实例。"""
    return get_sys_driver()


def _now() -> str:
    from business.tool.dateUtils import DateUtils
    return DateUtils.now()


from business.tool.uuid_gen import new_id as _new_id


# ═══════════════════════════════════════════════════════════
# 内部 — 通用查询（通过 backend）
# ═══════════════════════════════════════════════════════════

def _list(table: str, where: Optional[dict] = None, order_by: str = "create_time DESC",
          limit: int = 200, offset: int = 0) -> list[dict]:
    sql = f"SELECT * FROM {table} WHERE delete_flag='0'"
    params: list = []
    if where:
        for k, v in where.items():
            sql += f" AND {k}=?"
            params.append(v)
    sql += f" ORDER BY {order_by}"
    if limit > 0:
        sql += f" LIMIT {limit} OFFSET {offset}"
    return _db().fetchall_sync(sql, tuple(params))


def _count(table: str, where: Optional[dict] = None) -> int:
    sql = f"SELECT COUNT(*) AS cnt FROM {table} WHERE delete_flag='0'"
    params: list = []
    if where:
        for k, v in where.items():
            sql += f" AND {k}=?"
            params.append(v)
    row = _db().fetchone_sync(sql, tuple(params))
    return row["cnt"] if row else 0


def _get(table: str, pk_val: str, pk_col: str = "id") -> Optional[dict]:
    return _db().fetchone_sync(
        f"SELECT * FROM {table} WHERE {pk_col}=? AND delete_flag='0'",
        (pk_val,),
    )


def _insert(table: str, data: dict) -> dict:
    data = dict(data)
    if "id" not in data or not data["id"]:
        data["id"] = _new_id()
    now = _now()
    data.setdefault("create_time", now)
    data.setdefault("update_time", now)
    data.setdefault("delete_flag", "0")
    data.setdefault("create_user", "")
    data.setdefault("update_user", "")
    data.setdefault("is_system", "0")
    data.setdefault("name", "")
    data.setdefault("code", "")

    cols = list(data.keys())
    placeholders = ",".join(["?"] * len(cols))
    values = tuple(data[c] for c in cols)
    sql = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders})"
    _db().execute_sync(sql, values)
    return _get(table, data["id"])


def _update(table: str, pk_val: str, data: dict, pk_col: str = "id") -> Optional[dict]:
    data = dict(data)
    data.pop("id", None)
    data.pop("create_time", None)
    data.pop("delete_flag", None)
    data["update_time"] = _now()

    sets = [f"{k}=?" for k in data.keys()]
    values = list(data.values()) + [pk_val]
    sql = f"UPDATE {table} SET {','.join(sets)} WHERE {pk_col}=?"
    _db().execute_sync(sql, tuple(values))
    return _get(table, pk_val, pk_col)


def _delete(table: str, pk_val: str, pk_col: str = "id") -> bool:
    _db().execute_sync(
        f"UPDATE {table} SET delete_flag='1', update_time=? WHERE {pk_col}=?",
        (_now(), pk_val),
    )
    return True


def _delete_where(table: str, where: dict) -> int:
    sets = ["delete_flag='1'", "update_time=?"]
    params: list = [_now()]
    for k, v in where.items():
        sets.append(f"{k}=?")
        params.append(v)
    # reuse execute_sync - rowcount is stored, but SQLite returns lastrowid
    _db().execute_sync(
        f"UPDATE {table} SET {','.join(sets[:2])} WHERE {' AND '.join(sets[2:])}",
        tuple(params),
    )
    return 1  # SQLiteDriver returns lastrowid for UPDATE; accept 1 as success


def _search_keyword(table: str, keyword: str, columns: list[str],
                    extra_where: Optional[dict] = None,
                    order_by: str = "create_time DESC",
                    limit: int = 200, offset: int = 0) -> list[dict]:
    like = f"%{keyword}%"
    conds = " OR ".join([f"{c} LIKE ?" for c in columns])
    params: list = [like] * len(columns)
    sql = f"SELECT * FROM {table} WHERE delete_flag='0' AND ({conds})"
    if extra_where:
        for k, v in extra_where.items():
            sql += f" AND {k}=?"
            params.append(v)
    sql += f" ORDER BY {order_by}"
    if limit > 0:
        sql += f" LIMIT {limit} OFFSET {offset}"
    return _db().fetchall_sync(sql, tuple(params))


def _search_keyword_count(table: str, keyword: str, columns: list[str],
                          extra_where: Optional[dict] = None) -> int:
    like = f"%{keyword}%"
    conds = " OR ".join([f"{c} LIKE ?" for c in columns])
    params: list = [like] * len(columns)
    sql = f"SELECT COUNT(*) AS cnt FROM {table} WHERE delete_flag='0' AND ({conds})"
    if extra_where:
        for k, v in extra_where.items():
            sql += f" AND {k}=?"
            params.append(v)
    row = _db().fetchone_sync(sql, tuple(params))
    return row["cnt"] if row else 0


# ═══════════════════════════════════════════════════════════
# 用户 ontol_sys_user
# ═══════════════════════════════════════════════════════════

def list_users(keyword: str = "", limit: int = 200, offset: int = 0) -> list[dict]:
    if keyword:
        return _search_keyword("ontol_sys_user", keyword, ["name", "code", "email", "phone"],
                               order_by="create_time DESC", limit=limit, offset=offset)
    return _list("ontol_sys_user", order_by="create_time DESC", limit=limit, offset=offset)

def count_users(keyword: str = "") -> int:
    if keyword:
        return _search_keyword_count("ontol_sys_user", keyword, ["name", "code", "email", "phone"])
    return _count("ontol_sys_user")

def get_user(user_id: str) -> Optional[dict]: return _get("ontol_sys_user", user_id)
def create_user(data: dict) -> dict: return _insert("ontol_sys_user", data)
def update_user(user_id: str, data: dict) -> Optional[dict]: return _update("ontol_sys_user", user_id, data)
def delete_user(user_id: str) -> bool: return _delete("ontol_sys_user", user_id)


# ═══════════════════════════════════════════════════════════
# 角色 ontol_sys_role
# ═══════════════════════════════════════════════════════════

def list_roles(keyword: str = "", limit: int = 200, offset: int = 0) -> list[dict]:
    if keyword:
        return _search_keyword("ontol_sys_role", keyword, ["name", "code", "description"],
                               order_by="create_time DESC", limit=limit, offset=offset)
    return _list("ontol_sys_role", order_by="create_time DESC", limit=limit, offset=offset)

def count_roles(keyword: str = "") -> int:
    if keyword: return _search_keyword_count("ontol_sys_role", keyword, ["name", "code", "description"])
    return _count("ontol_sys_role")

def get_role(role_id: str) -> Optional[dict]: return _get("ontol_sys_role", role_id)
def create_role(data: dict) -> dict: return _insert("ontol_sys_role", data)
def update_role(role_id: str, data: dict) -> Optional[dict]: return _update("ontol_sys_role", role_id, data)
def delete_role(role_id: str) -> bool: return _delete("ontol_sys_role", role_id)


# ═══════════════════════════════════════════════════════════
# 权限 ontol_sys_permission
# ═══════════════════════════════════════════════════════════

def list_permissions(keyword: str = "", module: str = "", limit: int = 200, offset: int = 0) -> list[dict]:
    where = {"module": module} if module else None
    if keyword:
        return _search_keyword("ontol_sys_permission", keyword, ["name", "code", "module", "description"],
                               extra_where=where, order_by="module, create_time", limit=limit, offset=offset)
    return _list("ontol_sys_permission", where=where, order_by="module, create_time", limit=limit, offset=offset)

def count_permissions(keyword: str = "", module: str = "") -> int:
    where = {"module": module} if module else None
    if keyword: return _search_keyword_count("ontol_sys_permission", keyword, ["name", "code", "module", "description"], extra_where=where)
    return _count("ontol_sys_permission", where=where)

def get_permission(perm_id: str) -> Optional[dict]: return _get("ontol_sys_permission", perm_id)
def create_permission(data: dict) -> dict: return _insert("ontol_sys_permission", data)
def update_permission(perm_id: str, data: dict) -> Optional[dict]: return _update("ontol_sys_permission", perm_id, data)
def delete_permission(perm_id: str) -> bool: return _delete("ontol_sys_permission", perm_id)


# ═══════════════════════════════════════════════════════════
# 菜单 ontol_sys_menu
# ═══════════════════════════════════════════════════════════

def list_menus(keyword: str = "", limit: int = 500, offset: int = 0) -> list[dict]:
    if keyword:
        return _search_keyword("ontol_sys_menu", keyword, ["name", "code", "path"],
                               order_by="sort_order, id", limit=limit, offset=offset)
    return _list("ontol_sys_menu", order_by="sort_order, id", limit=limit, offset=offset)

def count_menus(keyword: str = "") -> int:
    if keyword: return _search_keyword_count("ontol_sys_menu", keyword, ["name", "code", "path"])
    return _count("ontol_sys_menu")

def get_menu(menu_id: str) -> Optional[dict]: return _get("ontol_sys_menu", menu_id)
def create_menu(data: dict) -> dict: return _insert("ontol_sys_menu", data)
def update_menu(menu_id: str, data: dict) -> Optional[dict]: return _update("ontol_sys_menu", menu_id, data)
def delete_menu(menu_id: str) -> bool: return _delete("ontol_sys_menu", menu_id)


# ═══════════════════════════════════════════════════════════
# 部门 ontol_sys_dept
# ═══════════════════════════════════════════════════════════

def list_depts(keyword: str = "", limit: int = 500, offset: int = 0) -> list[dict]:
    if keyword:
        return _search_keyword("ontol_sys_dept", keyword, ["name", "code", "leader"],
                               order_by="sort_order, id", limit=limit, offset=offset)
    return _list("ontol_sys_dept", order_by="sort_order, id", limit=limit, offset=offset)

def count_depts(keyword: str = "") -> int:
    if keyword: return _search_keyword_count("ontol_sys_dept", keyword, ["name", "code", "leader"])
    return _count("ontol_sys_dept")

def get_dept(dept_id: str) -> Optional[dict]: return _get("ontol_sys_dept", dept_id)
def create_dept(data: dict) -> dict: return _insert("ontol_sys_dept", data)
def update_dept(dept_id: str, data: dict) -> Optional[dict]: return _update("ontol_sys_dept", dept_id, data)
def delete_dept(dept_id: str) -> bool: return _delete("ontol_sys_dept", dept_id)


# ═══════════════════════════════════════════════════════════
# 角色组 ontol_sys_role_group
# ═══════════════════════════════════════════════════════════

def list_role_groups(keyword: str = "", limit: int = 200, offset: int = 0) -> list[dict]:
    if keyword:
        return _search_keyword("ontol_sys_role_group", keyword, ["name", "code", "description"],
                               order_by="create_time DESC", limit=limit, offset=offset)
    return _list("ontol_sys_role_group", order_by="create_time DESC", limit=limit, offset=offset)

def count_role_groups(keyword: str = "") -> int:
    if keyword: return _search_keyword_count("ontol_sys_role_group", keyword, ["name", "code", "description"])
    return _count("ontol_sys_role_group")

def get_role_group(group_id: str) -> Optional[dict]: return _get("ontol_sys_role_group", group_id)
def create_role_group(data: dict) -> dict: return _insert("ontol_sys_role_group", data)
def update_role_group(group_id: str, data: dict) -> Optional[dict]: return _update("ontol_sys_role_group", group_id, data)
def delete_role_group(group_id: str) -> bool: return _delete("ontol_sys_role_group", group_id)


# ═══════════════════════════════════════════════════════════
# 操作日志 ontol_sys_oper_log (只读)
# ═══════════════════════════════════════════════════════════

def list_oper_logs(keyword: str = "", module: str = "", status: str = "",
                   limit: int = 200, offset: int = 0) -> list[dict]:
    where = {}
    if module: where["module"] = module
    if status: where["status"] = status
    w = where if where else None
    if keyword:
        return _search_keyword("ontol_sys_oper_log", keyword,
                               ["operator_name", "module", "operation_type", "request_url", "operate_ip"],
                               extra_where=w, order_by="operate_time DESC", limit=limit, offset=offset)
    return _list("ontol_sys_oper_log", where=w, order_by="operate_time DESC", limit=limit, offset=offset)

def count_oper_logs(keyword: str = "", module: str = "", status: str = "") -> int:
    where = {}
    if module: where["module"] = module
    if status: where["status"] = status
    w = where if where else None
    if keyword:
        return _search_keyword_count("ontol_sys_oper_log", keyword,
                                     ["operator_name", "module", "operation_type", "request_url", "operate_ip"],
                                     extra_where=w)
    return _count("ontol_sys_oper_log", where=w)


# ═══════════════════════════════════════════════════════════
# 登录日志 ontol_sys_login_log (只读)
# ═══════════════════════════════════════════════════════════

def list_login_logs(keyword: str = "", status: str = "",
                    limit: int = 200, offset: int = 0) -> list[dict]:
    where = {"status": status} if status else None
    if keyword:
        return _search_keyword("ontol_sys_login_log", keyword,
                               ["username", "login_ip", "login_location", "browser", "os"],
                               extra_where=where, order_by="login_time DESC", limit=limit, offset=offset)
    return _list("ontol_sys_login_log", where=where, order_by="login_time DESC", limit=limit, offset=offset)

def count_login_logs(keyword: str = "", status: str = "") -> int:
    where = {"status": status} if status else None
    if keyword:
        return _search_keyword_count("ontol_sys_login_log", keyword,
                                     ["username", "login_ip", "login_location", "browser", "os"],
                                     extra_where=where)
    return _count("ontol_sys_login_log", where=where)


# ═══════════════════════════════════════════════════════════
# 关联表 — 查询
# ═══════════════════════════════════════════════════════════

def get_user_roles(user_id: str) -> list[dict]:
    return _db().fetchall_sync(
        "SELECT r.* FROM ontol_sys_role r "
        "INNER JOIN ontol_sys_user_role ur ON r.id=ur.role_id "
        "WHERE ur.user_id=? AND ur.delete_flag='0' AND r.delete_flag='0'",
        (user_id,),
    )

def get_user_depts(user_id: str) -> list[dict]:
    return _db().fetchall_sync(
        "SELECT d.*, ud.is_primary FROM ontol_sys_dept d "
        "INNER JOIN ontol_sys_user_dept ud ON d.id=ud.org_id "
        "WHERE ud.user_id=? AND ud.delete_flag='0' AND d.delete_flag='0'",
        (user_id,),
    )

def get_role_permissions(role_id: str) -> list[dict]:
    return _db().fetchall_sync(
        "SELECT p.* FROM ontol_sys_permission p "
        "INNER JOIN ontol_sys_role_permission rp ON p.id=rp.permission_id "
        "WHERE rp.role_id=? AND rp.delete_flag='0' AND p.delete_flag='0'",
        (role_id,),
    )

def get_role_menus(role_id: str) -> list[dict]:
    return _db().fetchall_sync(
        "SELECT m.* FROM ontol_sys_menu m "
        "INNER JOIN ontol_sys_role_menu rm ON m.id=rm.menu_id "
        "WHERE rm.role_id=? AND rm.delete_flag='0' AND m.delete_flag='0'",
        (role_id,),
    )

def get_role_scenes(role_id: str) -> list[dict]:
    return _db().fetchall_sync(
        "SELECT s.* FROM ontol_model_scene s "
        "INNER JOIN ontol_sys_role_scene_relation rs ON s.id=rs.model_scene_id "
        "WHERE rs.role_id=? AND rs.delete_flag='0' AND s.delete_flag='0'",
        (role_id,),
    )

def get_role_group_roles(group_id: str) -> list[dict]:
    return _db().fetchall_sync(
        "SELECT r.* FROM ontol_sys_role r "
        "INNER JOIN ontol_sys_role_group_relation rg ON r.id=rg.role_id "
        "WHERE rg.role_group_id=? AND rg.delete_flag='0' AND r.delete_flag='0'",
        (group_id,),
    )


# ═══════════════════════════════════════════════════════════
# 关联表 — 设置（先删旧再插新）
# ═══════════════════════════════════════════════════════════

def set_user_roles(user_id: str, role_ids: list[str]) -> None:
    backend = _db()
    backend.execute_sync(
        "UPDATE ontol_sys_user_role SET delete_flag='1', update_time=? WHERE user_id=?",
        (_now(), user_id),
    )
    now = _now()
    for rid in role_ids:
        backend.execute_sync(
            "INSERT INTO ontol_sys_user_role (id,name,code,user_id,role_id,create_time,update_time) "
            "VALUES (?,?,?,?,?,?,?)",
            (_new_id(), "", "", user_id, rid, now, now),
        )

def set_user_depts(user_id: str, dept_ids: list[str], primary_dept_id: str = "") -> None:
    backend = _db()
    backend.execute_sync(
        "UPDATE ontol_sys_user_dept SET delete_flag='1', update_time=? WHERE user_id=?",
        (_now(), user_id),
    )
    now = _now()
    for did in dept_ids:
        is_primary = "1" if did == primary_dept_id else "0"
        backend.execute_sync(
            "INSERT INTO ontol_sys_user_dept (id,name,code,user_id,org_id,is_primary,create_time,update_time) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (_new_id(), "", "", user_id, did, is_primary, now, now),
        )

def set_role_permissions(role_id: str, perm_ids: list[str]) -> None:
    backend = _db()
    backend.execute_sync(
        "UPDATE ontol_sys_role_permission SET delete_flag='1', update_time=? WHERE role_id=?",
        (_now(), role_id),
    )
    now = _now()
    for pid in perm_ids:
        backend.execute_sync(
            "INSERT INTO ontol_sys_role_permission (id,name,code,role_id,permission_id,create_time,update_time) "
            "VALUES (?,?,?,?,?,?,?)",
            (_new_id(), "", "", role_id, pid, now, now),
        )

def set_role_menus(role_id: str, menu_ids: list[str]) -> None:
    backend = _db()
    backend.execute_sync(
        "UPDATE ontol_sys_role_menu SET delete_flag='1', update_time=? WHERE role_id=?",
        (_now(), role_id),
    )
    now = _now()
    for mid in menu_ids:
        backend.execute_sync(
            "INSERT INTO ontol_sys_role_menu (id,name,code,role_id,menu_id,create_time,update_time) "
            "VALUES (?,?,?,?,?,?,?)",
            (_new_id(), "", "", role_id, mid, now, now),
        )

def set_role_scenes(role_id: str, scene_ids: list[str]) -> None:
    backend = _db()
    backend.execute_sync(
        "UPDATE ontol_sys_role_scene_relation SET delete_flag='1', update_time=? WHERE role_id=?",
        (_now(), role_id),
    )
    now = _now()
    for sid in scene_ids:
        backend.execute_sync(
            "INSERT INTO ontol_sys_role_scene_relation (id,name,code,role_id,model_scene_id,create_time,update_time) "
            "VALUES (?,?,?,?,?,?,?)",
            (_new_id(), "", "", role_id, sid, now, now),
        )

def set_role_group_roles(group_id: str, role_ids: list[str]) -> None:
    backend = _db()
    backend.execute_sync(
        "UPDATE ontol_sys_role_group_relation SET delete_flag='1', update_time=? WHERE role_group_id=?",
        (_now(), group_id),
    )
    now = _now()
    for rid in role_ids:
        backend.execute_sync(
            "INSERT INTO ontol_sys_role_group_relation (id,name,code,role_group_id,role_id,create_time,update_time) "
            "VALUES (?,?,?,?,?,?,?)",
            (_new_id(), "", "", group_id, rid, now, now),
        )


# ═══════════════════════════════════════════════════════════
# 辅助 — 下拉框数据
# ═══════════════════════════════════════════════════════════

def list_all_roles() -> list[dict]:
    return _list("ontol_sys_role", where={"status": "1"}, order_by="code", limit=0)

def list_all_permissions_flat() -> list[dict]:
    return _list("ontol_sys_permission", order_by="module, code", limit=0)

def list_all_depts_flat() -> list[dict]:
    return _list("ontol_sys_dept", order_by="sort_order, id", limit=0)

def list_all_scenes_flat() -> list[dict]:
    return _list("ontol_model_scene", order_by="create_time DESC", limit=0)
