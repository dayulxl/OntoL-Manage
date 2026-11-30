"""
项目管理 API 路由
===============
ontol_project_management 表 CRUD。
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

router = APIRouter(tags=["Project"])


class CreateProjectBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=200, description="项目名称")
    code: str = Field(default="", description="项目编码（唯一，空则自动生成）")
    project_desc: str = Field(default="", description="项目描述")
    biz_data_path: str = Field(default="", description="业务数据信息表路径")
    graph_data_path: str = Field(default="", description="本体信息表（图）路径")


class UpdateProjectBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None)
    project_desc: str | None = Field(default=None)
    status: str | None = Field(default=None, description="状态: 0开启/1关闭/2归档")
    biz_data_path: str | None = Field(default=None, description="业务数据信息表路径")
    graph_data_path: str | None = Field(default=None, description="本体信息表（图）路径")


@router.get("/projects")
async def list_projects(keyword: str = Query(default="", description="按名称/编码/描述模糊搜索")):
    """获取项目列表。"""
    from business.project import get_project_list as _svc
    return {"code": 200, "data": _svc(keyword)}


@router.get("/projects/{pid}")
async def get_project(pid: str):
    """按 ID 获取项目。"""
    from business.project import get_project_by_id as _svc
    result = _svc(pid)
    if not result:
        raise HTTPException(status_code=404, detail="项目不存在")
    return {"code": 200, "data": result}


@router.post("/projects")
async def create_project(body: CreateProjectBody):
    """创建项目。"""
    from business.project import create_project as _svc
    try:
        return {"code": 200, "data": _svc(body.name, body.code, body.project_desc,
                   body.biz_data_path, body.graph_data_path)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/projects/{pid}")
async def update_project(pid: str, body: UpdateProjectBody):
    """更新项目。"""
    from business.project import update_project as _svc
    try:
        result = _svc(
            pid,
            name=body.name, code=body.code,
            project_desc=body.project_desc, status=body.status,
            biz_data_path=body.biz_data_path, graph_data_path=body.graph_data_path,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not result:
        raise HTTPException(status_code=404, detail="项目不存在")
    return {"code": 200, "data": result}


@router.delete("/projects/{pid}")
async def delete_project(pid: str):
    """物理删除项目。"""
    from business.project import delete_project as _svc
    ok = _svc(pid)
    if not ok:
        raise HTTPException(status_code=404, detail="项目不存在")
    return {"code": 200, "message": "ok"}
