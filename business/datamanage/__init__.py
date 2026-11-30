"""
数据管理业务逻辑层
------------------
数据源 / 数据源类型 / 日志 的业务规则与流程编排。
调用 infrastructure/db/datamanage_repo.py 获取数据，做校验与变换后返回。

[FIX] 从 gateway/routes/datamanage_routes.py 迁移业务逻辑至此。
"""
from infrastructure.db.datamanage_repo import (
    list_datasources as _repo_list_ds,
    get_datasource as _repo_get_ds,
    create_datasource as _repo_create_ds,
    update_datasource as _repo_update_ds,
    delete_datasource as _repo_delete_ds,
    list_datasource_types as _repo_list_types,
    get_datasource_type as _repo_get_type,
    create_datasource_type as _repo_create_type,
    update_datasource_type as _repo_update_type,
    soft_delete_datasource_type as _repo_delete_type,
    list_logs as _repo_list_logs,
    log_stats as _repo_log_stats,
    overall_stats as _repo_stats,
)
from business.datamanage.datasource_executor import execute_datasource_query, execute_oracle_sql


# =========================================================================
# 数据源 CRUD
# =========================================================================

def list_datasources() -> list[dict]:
    """获取全部数据源列表。"""
    return _repo_list_ds()


def get_datasource(ds_id: int) -> dict:
    """
    获取单条数据源。
    Raises ValueError 若不存在。
    """
    row = _repo_get_ds(ds_id)
    if row is None:
        raise ValueError(f"数据源不存在: id={ds_id}")
    return row


def create_datasource(data: dict) -> dict:
    """创建数据源。name 为必填字段。"""
    if not data.get("name", "").strip():
        raise ValueError("数据源名称不能为空")
    return _repo_create_ds(data)


def update_datasource(ds_id: int, data: dict) -> dict:
    """
    部分更新数据源。
    Raises ValueError 若数据源不存在。
    """
    existing = _repo_get_ds(ds_id)
    if existing is None:
        raise ValueError(f"数据源不存在: id={ds_id}")
    return _repo_update_ds(ds_id, data)


def delete_datasource(ds_id: int) -> dict:
    """
    物理删除数据源。
    Raises ValueError 若数据源不存在。
    """
    existing = _repo_get_ds(ds_id)
    if existing is None:
        raise ValueError(f"数据源不存在: id={ds_id}")
    _repo_delete_ds(ds_id)
    return {"deleted": True, "id": ds_id}


# =========================================================================
# 数据源类型 CRUD
# =========================================================================

def list_datasource_types() -> list[dict]:
    """获取全部数据源类型列表（未软删除）。"""
    return _repo_list_types()


def get_datasource_type(tid: str) -> dict:
    """
    获取单条数据源类型。
    Raises ValueError 若不存在。
    """
    row = _repo_get_type(tid)
    if row is None:
        raise ValueError(f"数据源类型不存在: id={tid}")
    return row


def create_datasource_type(data: dict) -> dict:
    """创建数据源类型。name 为必填字段。"""
    if not data.get("name", "").strip():
        raise ValueError("分类名称不能为空")
    return _repo_create_type(data)


def update_datasource_type(tid: str, data: dict) -> dict:
    """
    部分更新数据源类型。
    系统预设类型禁止修改。
    Raises ValueError 若不存在。
    Raises PermissionError 若是系统预设。
    """
    existing = _repo_get_type(tid)
    if existing is None:
        raise ValueError(f"数据源类型不存在: id={tid}")
    if existing.get("is_system") == "1":
        raise PermissionError("系统预设类型不可修改")
    return _repo_update_type(tid, data)


def delete_datasource_type(tid: str) -> dict:
    """
    软删除数据源类型。
    系统预设类型禁止删除。
    """
    existing = _repo_get_type(tid)
    if existing is None:
        raise ValueError(f"数据源类型不存在: id={tid}")
    if existing.get("is_system") == "1":
        raise PermissionError("系统预设类型不可删除")
    _repo_delete_type(tid)
    return {"deleted": True, "id": tid}


# =========================================================================
# 数据源日志
# =========================================================================

def list_datasource_logs(
    datasource_id: str = "",
    biz_id: str = "",
    batch_no: str = "",
    date_from: str = "",
    date_to: str = "",
    page: int = 1,
    page_size: int = 50,
) -> dict:
    """查询数据源日志，带可选筛选条件 + 分页。"""
    return _repo_list_logs(
        datasource_id=datasource_id,
        biz_id=biz_id,
        batch_no=batch_no,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


def get_datasource_log_stats() -> dict:
    """日志概览统计。"""
    return _repo_log_stats()


def get_overall_stats() -> dict:
    """数据管理总览统计。"""
    return _repo_stats()
