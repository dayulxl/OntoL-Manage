"""本体治理 API：受限发布、质量门禁、规则和推理证据。"""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from business.governance import (
    GovernanceError,
    GovernanceNotFoundError,
    create_release,
    create_rule,
    evaluate_release_quality,
    get_impact_report,
    get_inference_proof,
    get_release,
    list_inference_runs,
    list_releases,
    list_rules,
    publish_release,
    test_rule,
    transition_release,
    transition_rule,
)
from business.security.auth_service import load_permissions, verify_token
from infrastructure.db.user_repo import find_user_by_id

router = APIRouter(prefix="/governance", tags=["Ontology Governance"])


async def _actor(request: Request, permission: str) -> str:
    """治理模块独立鉴权，避免依赖当前未全局启用的 AuthMiddleware。"""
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
    try:
        permissions = await load_permissions(user_id)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="无法加载治理权限") from exc
    if "*" not in permissions and permission not in permissions:
        raise HTTPException(status_code=403, detail="没有执行该本体治理操作的权限")
    return user_id


async def _call(func, *args):
    """在线程池中执行同步治理服务，并把业务错误映射为 HTTP 状态码。"""
    try:
        return await asyncio.to_thread(func, *args)
    except GovernanceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except GovernanceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


async def _call_async(func, *args):
    """执行异步治理服务（含图门禁），并把业务错误映射为 HTTP 状态码。"""
    try:
        return await func(*args)
    except GovernanceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except GovernanceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


class ReleaseCreateBody(BaseModel):
    """创建发布草稿的请求体；审计主体只能来自 JWT，不接受请求体提交。"""
    model_config = {"extra": "forbid"}
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)


class RuleCreateBody(BaseModel):
    """创建规则草稿的请求体；定义与夹具只接受白名单声明式结构。"""
    model_config = {"extra": "forbid"}
    rule_key: str = Field(..., min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)
    definition: dict[str, Any] = Field(default_factory=dict)
    test_cases: list[dict[str, Any]] = Field(default_factory=list, max_length=50)


@router.get("/releases")
async def releases(request: Request, limit: int = Query(default=100, ge=1, le=200)):
    """列出发布版本。"""
    await _actor(request, "governance:view")
    return {"code": 200, "data": await _call(list_releases, limit)}


@router.post("/releases", status_code=201)
async def release_create(request: Request, body: ReleaseCreateBody):
    """创建发布草稿并冻结当前语义快照。"""
    actor = await _actor(request, "governance:edit")
    return {"code": 201, "data": await _call(create_release, body.name, body.description, actor)}


@router.get("/releases/{release_id}")
async def release_detail(request: Request, release_id: str):
    """查看单个发布版本及其冻结快照。"""
    await _actor(request, "governance:view")
    return {"code": 200, "data": await _call(get_release, release_id)}


@router.post("/releases/{release_id}/approve")
async def release_approve(request: Request, release_id: str):
    """审批发布草稿。"""
    actor = await _actor(request, "governance:approve")
    return {"code": 200, "data": await _call(transition_release, release_id, "APPROVED", actor)}


@router.post("/releases/{release_id}/publish")
async def release_publish(request: Request, release_id: str):
    """通过质量门禁后发布版本。"""
    actor = await _actor(request, "governance:approve")
    return {"code": 200, "data": await _call_async(publish_release, release_id, actor)}


@router.post("/releases/{release_id}/deprecate")
async def release_deprecate(request: Request, release_id: str):
    """废弃已发布版本。"""
    actor = await _actor(request, "governance:approve")
    return {"code": 200, "data": await _call(transition_release, release_id, "DEPRECATED", actor)}


@router.get("/impact")
async def impact_report(request: Request, limit: int = Query(default=100, ge=1, le=200), cursor: int = Query(default=0, ge=0)):
    """以已发布基线为参照计算变更影响。"""
    await _actor(request, "governance:view")
    return {"code": 200, "data": await _call(get_impact_report, limit, cursor)}


@router.get("/quality-gate")
async def quality_gate(request: Request, release_id: str | None = None):
    """执行发布前质量门禁（元数据 + 已发布规则 + 图实例）。"""
    await _actor(request, "governance:view")
    return {"code": 200, "data": await _call_async(evaluate_release_quality, release_id)}


@router.get("/rules")
async def governance_rules(request: Request, limit: int = Query(default=100, ge=1, le=200)):
    """列出治理规则版本。"""
    await _actor(request, "governance:view")
    return {"code": 200, "data": await _call(list_rules, limit)}


@router.post("/rules", status_code=201)
async def governance_rule_create(request: Request, body: RuleCreateBody):
    """创建治理规则草稿。"""
    actor = await _actor(request, "governance:edit")
    args = (body.rule_key, body.name, body.description, body.definition, body.test_cases, actor)
    return {"code": 201, "data": await _call(create_rule, *args)}


@router.post("/rules/{rule_id}/approve")
async def governance_rule_approve(request: Request, rule_id: str):
    """审批治理规则版本。"""
    actor = await _actor(request, "governance:approve")
    return {"code": 200, "data": await _call(transition_rule, rule_id, "APPROVED", actor)}


@router.post("/rules/{rule_id}/publish")
async def governance_rule_publish(request: Request, rule_id: str):
    """发布治理规则版本（必须已在当前内容下通过测试）。"""
    actor = await _actor(request, "governance:approve")
    return {"code": 200, "data": await _call(transition_rule, rule_id, "PUBLISHED", actor)}


@router.post("/rules/{rule_id}/test")
async def governance_rule_test(request: Request, rule_id: str):
    """在声明式白名单解释器上执行该规则版本自带的测试夹具。"""
    await _actor(request, "governance:edit")
    return {"code": 200, "data": await _call(test_rule, rule_id)}


@router.get("/inference-runs")
async def inference_runs(request: Request, limit: int = Query(default=50, ge=1, le=200)):
    """列出推理运行记录。"""
    await _actor(request, "governance:view")
    return {"code": 200, "data": await _call(list_inference_runs, limit)}


@router.get("/inference-runs/{run_id}/proof")
async def inference_proof(request: Request, run_id: str, after_sequence: int = Query(default=0, ge=0), limit: int = Query(default=100, ge=1, le=200)):
    """按序号游标读取一次推理的证据链。"""
    await _actor(request, "governance:view")
    return {"code": 200, "data": await _call(get_inference_proof, run_id, after_sequence, limit)}
