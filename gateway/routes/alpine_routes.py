"""
Alpine 通用组件 API 路由
======================
为 alpineGrid / alpineForm 提供通用 JSON API。

3 个端点：
  GET  /alpine/{table}        — 列表查询（分页、搜索、排序）
  GET  /alpine/{table}/{id}   — 单条查询（id="_meta" 返回表元信息）
  POST /alpine/{table}        — 保存（_mode=create|update）+ 删除（_mode=delete）
"""
from fastapi import APIRouter, HTTPException, Query, Request

router = APIRouter(tags=["Alpine"])

# ═══════════════════════════════════════════════════════════════
# API 1: 列表查询
# ═══════════════════════════════════════════════════════════════

@router.get("/alpine/{table}")
async def list_rows(
    table: str,
    page: int = Query(default=0, ge=0, description="页码（从 0 开始）"),
    page_size: int = Query(default=20, ge=1, le=500, description="每页条数"),
    search: str = Query(default="", description="搜索关键词"),
    search_keys: str = Query(default="", description="搜索字段，逗号分隔"),
    order_by: str = Query(default="", description="排序字段"),
    order_dir: str = Query(default="asc", pattern="^(asc|desc)$", description="排序方向"),
):
    """分页列表查询。"""
    from business.alpine.alpineService import create_service
    svc = create_service()
    try:
        result = svc.list_rows(
            table,
            page=page, page_size=page_size,
            search=search, search_keys=search_keys,
            order_by=order_by, order_dir=order_dir,
        )
        return {"ok": True, "data": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ═══════════════════════════════════════════════════════════════
# API 2: 单条 / 元信息
# ═══════════════════════════════════════════════════════════════

@router.get("/alpine/{table}/{row_id}")
async def get_row(table: str, row_id: str):
    """获取单行数据。row_id="_meta" 时返回表的字段元信息。"""
    from business.alpine.alpineService import create_service
    svc = create_service()
    try:
        if row_id == "_meta":
            # 返回表字段信息供表单渲染
            from business.alpine.alpineService import TABLE_REGISTRY
            entry = TABLE_REGISTRY.get(table)
            if not entry:
                raise HTTPException(status_code=400, detail=f"未注册的表: {table}")
            from infrastructure.db.db_driver import get_driver
            driver = get_driver()
            cols = driver.fetchall_sync(f"PRAGMA table_info('{entry[0]}')")
            fields = []
            for c in cols:
                fields.append({
                    "key": c["name"],
                    "type": _sqlite_type_to_field(c["type"]),
                    "required": c["notnull"] == 1 and c["dflt_value"] is None,
                    "pk": c["pk"] == 1,
                })
            return {"ok": True, "data": {"table": entry[0], "pk": entry[1], "fields": fields}}
        row = svc.get_row(table, row_id)
        if row is None:
            raise HTTPException(status_code=404, detail="记录不存在")
        return {"ok": True, "data": row}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


def _sqlite_type_to_field(col_type: str) -> str:
    """SQLite 类型 → 表单字段类型。"""
    t = col_type.upper()
    if "INT" in t: return "number"
    if "REAL" in t or "FLOAT" in t: return "number"
    if "TEXT" in t and ("VARCHAR" in t and any(c in t for c in "255 100 50 32")): return "text"
    return "text"


# ═══════════════════════════════════════════════════════════════
# API 3: 保存 / 删除
# ═══════════════════════════════════════════════════════════════

@router.post("/alpine/{table}")
async def save_row(table: str, request: Request):
    """保存（新增/更新）或删除一行。body 中 _mode 决定行为。"""
    from business.alpine.alpineService import create_service
    svc = create_service()
    try:
        body = await request.json()
        mode = body.pop("_mode", "create")
        if mode == "delete":
            row_id = body.get("id")
            if not row_id:
                raise HTTPException(status_code=400, detail="删除需要提供 id")
            svc.delete_row(table, row_id)
            return {"ok": True, "deleted": True}
        row = svc.save_row(table, body)
        return {"ok": True, "data": row}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
