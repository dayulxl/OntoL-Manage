"""
数据质量分析 API
----------------
GET /api/v1/quality/report → 全维度数据质量报告
"""
import asyncio

from fastapi import APIRouter, HTTPException, Request

from business.quality.analyzer import analyze_all
from business.security.auth_service import load_permissions, verify_token
from infrastructure.db.user_repo import find_user_by_id

router = APIRouter(tags=["Data Quality"])


async def _require_governance_view(request: Request) -> None:
    """质量预检独立鉴权，不依赖当前可能关闭的全局鉴权中间件。"""
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer ") or not authorization[7:].strip():
        raise HTTPException(status_code=401, detail="未提供认证凭证")
    payload = verify_token(authorization[7:].strip())
    user_id = (payload or {}).get("user_id", "").strip()
    if not user_id:
        raise HTTPException(status_code=401, detail="Token 无效或缺少用户主体")
    user = await asyncio.to_thread(find_user_by_id, user_id)
    if not user or str(user.get("status", "0")) != "1":
        raise HTTPException(status_code=401, detail="用户不存在或已停用")
    permissions = await load_permissions(user_id)
    if "*" not in permissions and "governance:view" not in permissions:
        raise HTTPException(status_code=403, detail="没有查看本体治理质量的权限")


@router.get("/api/v1/quality/report")
async def get_quality_report(request: Request):
    """获取受权限保护的本体质量预检报告。"""
    await _require_governance_view(request)
    report = await asyncio.to_thread(analyze_all)
    return {
        "code": 200,
        "data": {
            "overall_score": report.overall_score,
            "dimensions": [
                {
                    "name": d.name,
                    "label": d.label,
                    "score": d.score,
                    "status": d.status,
                    "detail": d.detail,
                    "issues": d.issues,
                    "issue_count": d.issue_count,
                    "blocking_count": d.blocking_count,
                }
                for d in report.dimensions
            ],
            "summary": report.summary,
            "table_counts": report.table_counts,
            "chart_data": report.chart_data,
            "detail_tables": report.detail_tables,
            "quality_gate": report.quality_gate,
            "generated_at": report.generated_at,
        },
    }
