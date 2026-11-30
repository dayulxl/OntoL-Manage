"""
数据管理 API 路由
----------------
数据源配置 + 数据源类型 + 日志查询。
[FIX] 业务逻辑迁移至 business/datamanage/，路由只做参数解析 + 调用 + HTTP 响应格式化。
"""
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(tags=["DataManage"])


# =========================================================================
# Pydantic 模型
# =========================================================================

class DatasourceCreate(BaseModel):
    name: str = Field(..., description="数据源名称")
    code: str = Field("", description="数据源编码")
    ontol_datasource_type_id: str = Field("", description="数据源类型ID")
    username: str = Field("", description="用户名")
    url_path: str = Field("", description="连接 URL/路径")
    password: str = Field("", description="加密后的密码")
    config_extra: str = Field("{}", description="额外配置 JSON")
    status: int = Field(1, description="状态 0-禁用 1-启用")
    created_by: str = Field("", description="创建人")


class DatasourceUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    ontol_datasource_type_id: Optional[str] = None
    username: Optional[str] = None
    url_path: Optional[str] = None
    password: Optional[str] = None
    config_extra: Optional[str] = None
    status: Optional[int] = None


class DatasourceTypeCreate(BaseModel):
    name: str = Field(..., description="类型名称")
    datasource_description: str = Field("", description="描述")
    is_system: str = Field("0", description="0=自定义 1=系统预设")


class DatasourceTypeUpdate(BaseModel):
    name: Optional[str] = None
    datasource_description: Optional[str] = None


class OracleExecuteRequest(BaseModel):
    url: str = Field(..., description="连接地址 host 或 host:port")
    username: str = Field(..., description="用户名")
    password: str = Field("", description="密码")
    service_name: str = Field("", description="服务名（与 sid 二选一，sid 优先）")
    sid: str = Field("", description="SID")
    sql: str = Field(..., description="执行的 SQL 语句")
    params: Optional[dict] = Field(None, description="SQL 参数 dict（可选）")


# =========================================================================
# 数据源 CRUD
# =========================================================================

@router.get("/datamanage/datasources")
async def list_datasources():
    from business.datamanage import list_datasources as _svc
    return _svc()


@router.get("/datamanage/datasources/{ds_id}")
async def get_datasource(ds_id: int):
    from business.datamanage import get_datasource as _svc
    try:
        return _svc(ds_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/datamanage/datasources", status_code=201)
async def create_datasource(body: DatasourceCreate):
    from business.datamanage import create_datasource as _svc
    try:
        return _svc(body.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/datamanage/datasources/{ds_id}")
async def update_datasource(ds_id: int, body: DatasourceUpdate):
    from business.datamanage import update_datasource as _svc
    try:
        return _svc(ds_id, body.model_dump(exclude_none=True))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/datamanage/datasources/{ds_id}")
async def delete_datasource(ds_id: int):
    from business.datamanage import delete_datasource as _svc
    try:
        return _svc(ds_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# =========================================================================
# 数据源类型 CRUD
# =========================================================================

@router.get("/datamanage/datasource-types")
async def list_datasource_types():
    from business.datamanage import list_datasource_types as _svc
    return _svc()


@router.get("/datamanage/datasource-types/{id}")
async def get_datasource_type(id: str):
    from business.datamanage import get_datasource_type as _svc
    try:
        return _svc(id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/datamanage/datasource-types", status_code=201)
async def create_datasource_type(body: DatasourceTypeCreate):
    from business.datamanage import create_datasource_type as _svc
    try:
        return _svc(body.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/datamanage/datasource-types/{id}")
async def update_datasource_type(id: str, body: DatasourceTypeUpdate):
    from business.datamanage import update_datasource_type as _svc
    try:
        return _svc(id, body.model_dump(exclude_none=True))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.delete("/datamanage/datasource-types/{id}")
async def delete_datasource_type(id: str):
    from business.datamanage import delete_datasource_type as _svc
    try:
        return _svc(id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


# =========================================================================
# 数据源日志
# =========================================================================

@router.get("/datamanage/datasource-logs")
async def list_datasource_logs(
    datasource_id: str = "",
    biz_id: str = "",
    batch_no: str = "",
    date_from: str = "",
    date_to: str = "",
    page: int = 1,
    page_size: int = 50,
):
    from business.datamanage import list_datasource_logs as _svc
    return _svc(
        datasource_id=datasource_id, biz_id=biz_id, batch_no=batch_no,
        date_from=date_from, date_to=date_to, page=page, page_size=page_size,
    )


@router.get("/datamanage/datasource-logs/stats")
async def datasource_log_stats():
    from business.datamanage import get_datasource_log_stats as _svc
    return _svc()


# =========================================================================
# 总览统计
# =========================================================================

@router.get("/datamanage/stats")
async def datamanage_stats():
    from business.datamanage import get_overall_stats as _svc
    return _svc()


@router.post("/datamanage/execute-oracle")
async def execute_oracle(body: OracleExecuteRequest):
    """Oracle 通用 SQL 执行（对外端点）。"""
    from business.datamanage import execute_oracle_sql
    try:
        result = await execute_oracle_sql(
            url=body.url, username=body.username, password=body.password,
            service_name=body.service_name, sid=body.sid,
            sql=body.sql, params=body.params,
        )
        return {"code": 200, "data": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Oracle 执行失败: {e}")
