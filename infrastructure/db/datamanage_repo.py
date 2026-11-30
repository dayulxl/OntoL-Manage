"""
数据管理 SQLite 数据访问层
-------------------------
ontol_datasource / ontol_datasource_type / ontol_datasource_log 的数据访问。
所有方法使用 sync DatabaseDriver，遵循 Row→dict 返回约定。

[FIX] 新增 repo 层，将 datamanage_routes 中的裸 SQL 迁移至此。
"""
from typing import Optional

from business.tool.uuid_gen import new_id
from infrastructure.db.db_driver import get_driver


# =========================================================================
# 内部辅助
# =========================================================================

def _q(sql: str, params: tuple = ()) -> list[dict]:
    """执行只读查询，返回 list[dict]"""
    backend = get_driver()
    return backend.fetchall_sync(sql, params)


def _exec(sql: str, params: tuple = ()) -> int:
    """执行写入操作，返回 lastrowid"""
    backend = get_driver()
    return backend.execute_sync(sql, params) or 0


# =========================================================================
# 数据源 CRUD
# =========================================================================

def list_datasources() -> list[dict]:
    """查询全部数据源，按创建时间倒序。"""
    return _q("SELECT * FROM ontol_datasource ORDER BY create_time DESC")


def get_datasource(ds_id: int) -> Optional[dict]:
    """按主键获取单条数据源。"""
    rows = _q("SELECT * FROM ontol_datasource WHERE id=?", (ds_id,))
    return rows[0] if rows else None


def get_datasource_by_code(code: str) -> Optional[dict]:
    """按业务编码 code 获取单条数据源（动态数据源 db_code 匹配用）。"""
    if not code:
        return None
    rows = _q("SELECT * FROM ontol_datasource WHERE code=? LIMIT 1", (code,))
    return rows[0] if rows else None


def create_datasource(data: dict) -> dict:
    """创建数据源，返回完整记录。"""
    rowid = _exec(
        "INSERT INTO ontol_datasource "
        "(name, code, ontol_datasource_type_id, username, url_path, "
        " password, config_extra, status, created_by) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (
            data["name"],
            data.get("code", ""),
            data.get("ontol_datasource_type_id", ""),
            data.get("username", ""),
            data.get("url_path", ""),
            data.get("password", ""),
            data.get("config_extra", "{}"),
            data.get("status", 1),
            data.get("created_by", ""),
        ),
    )
    return get_datasource(rowid)


def update_datasource(ds_id: int, data: dict) -> Optional[dict]:
    """按主键部分更新数据源，返回更新后的完整记录。"""
    if not data:
        return get_datasource(ds_id)
    sets = [f"{col}=?" for col in data]
    params = list(data.values()) + [ds_id]
    _exec(f"UPDATE ontol_datasource SET {', '.join(sets)} WHERE id=?", tuple(params))
    return get_datasource(ds_id)


def delete_datasource(ds_id: int) -> None:
    """物理删除数据源。"""
    _exec("DELETE FROM ontol_datasource WHERE id=?", (ds_id,))


# =========================================================================
# 数据源类型 CRUD
# =========================================================================

def list_datasource_types() -> list[dict]:
    """查询全部数据源类型（未软删除），系统预设优先，按创建时间排序。"""
    return _q(
        "SELECT * FROM ontol_datasource_type "
        "WHERE delete_flag='0' "
        "ORDER BY is_system DESC, create_time ASC"
    )


def get_datasource_type(tid: str) -> Optional[dict]:
    """按主键获取单条数据源类型。"""
    rows = _q(
        "SELECT * FROM ontol_datasource_type WHERE id=? AND delete_flag='0'",
        (tid,),
    )
    return rows[0] if rows else None


def create_datasource_type(data: dict) -> dict:
    """创建数据源类型，自动生成 32 位 UUID 主键。"""
    tid = new_id()
    _exec(
        "INSERT INTO ontol_datasource_type (id, name, datasource_description, is_system) "
        "VALUES (?,?,?,?)",
        (tid, data["name"], data.get("datasource_description", ""), data.get("is_system", "0")),
    )
    return get_datasource_type(tid)


def update_datasource_type(tid: str, data: dict) -> Optional[dict]:
    """按主键部分更新数据源类型。"""
    if not data:
        return get_datasource_type(tid)
    sets = [f"{col}=?" for col in data]
    params = list(data.values()) + [tid]
    _exec(f"UPDATE ontol_datasource_type SET {', '.join(sets)} WHERE id=?", tuple(params))
    return get_datasource_type(tid)


def soft_delete_datasource_type(tid: str) -> None:
    """软删除数据源类型（设置 delete_flag='1'）。"""
    _exec("UPDATE ontol_datasource_type SET delete_flag='1' WHERE id=?", (tid,))


# =========================================================================
# 数据源日志
# =========================================================================

def list_logs(
    datasource_id: str = "",
    biz_id: str = "",
    batch_no: str = "",
    date_from: str = "",
    date_to: str = "",
    page: int = 1,
    page_size: int = 50,
) -> dict:
    """查询数据源日志，关联数据源名称，支持筛选 + 分页。"""
    where: list[str] = []
    params: list = []

    if datasource_id:
        where.append("l.ontol_datasource_id = ?")
        params.append(datasource_id)
    if biz_id:
        where.append("l.biz_id LIKE ?")
        params.append(f"%{biz_id}%")
    if batch_no:
        where.append("l.batch_no LIKE ?")
        params.append(f"%{batch_no}%")
    if date_from:
        where.append("l.create_time >= ?")
        params.append(date_from)
    if date_to:
        where.append("l.create_time <= ?")
        params.append(date_to + " 23:59:59.999")

    where_clause = ("WHERE " + " AND ".join(where)) if where else ""

    # 总数
    count_row = _q(
        f"SELECT count(*) as cnt FROM ontol_datasource_log l {where_clause}",
        tuple(params),
    )
    total = count_row[0]["cnt"] if count_row else 0

    # 分页
    offset = (page - 1) * page_size
    rows = _q(
        f"""SELECT l.*, d.name as datasource_name
            FROM ontol_datasource_log l
            LEFT JOIN ontol_datasource d ON CAST(d.id AS TEXT) = l.ontol_datasource_id
            {where_clause}
            ORDER BY l.create_time DESC
            LIMIT ? OFFSET ?""",
        tuple(params) + (page_size, offset),
    )

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size) if total else 0,
        "data": rows,
    }


def log_stats() -> dict:
    """日志概览统计：总数 + 今日新增。"""
    total = _q("SELECT count(*) as cnt FROM ontol_datasource_log")[0]["cnt"]
    today = _q(
        "SELECT count(*) as cnt FROM ontol_datasource_log "
        "WHERE date(create_time) = date('now')"
    )[0]["cnt"]
    return {"total": total, "today": today}


def overall_stats() -> dict:
    """数据管理总览：数据源数 + 类型数。"""
    ds = _q("SELECT count(*) as cnt FROM ontol_datasource")[0]["cnt"]
    tp = _q("SELECT count(*) as cnt FROM ontol_datasource_type WHERE delete_flag='0'")[0]["cnt"]
    return {"datasources": ds, "datasource_types": tp}
