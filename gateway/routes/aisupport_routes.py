"""场景合同助手使用的 AISupport 同源只读接口。"""

from fastapi import APIRouter, HTTPException, Query, Request

from business.aisupport import AISupportRequestError, get_contract_structure_data, get_user_info
from business.scene_chat_test.contract_reasoning import validate_contract
from gateway.middleware.auth import get_active_request_identity

router = APIRouter(tags=["AISupport"])


async def _require_active_user(request: Request) -> dict:
    """AISupport 返回人员与合同数据，必须由有效系统账号访问。"""
    identity = await get_active_request_identity(request)
    if not identity:
        raise HTTPException(status_code=401, detail="未登录、账号已停用或登录已失效")
    return identity


@router.get("/aisupport/user-info")
async def aisupport_user_info(request: Request, workcode: str = Query(..., min_length=1)):
    """按工号转发查询人员与部门信息。"""
    await _require_active_user(request)
    try:
        return await get_user_info(workcode.strip())
    except AISupportRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/aisupport/contract-structure")
async def aisupport_contract_structure(request: Request, requestid: str = Query(..., min_length=1)):
    """按流程 ID 转发查询合同结构化信息。"""
    await _require_active_user(request)
    try:
        return await get_contract_structure_data(requestid.strip())
    except AISupportRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/public/contract-assistant/user-info")
async def public_contract_user_info(workcode: str = Query(..., min_length=1)):
    """External workflow users can load the public contract scene without a system account."""
    try:
        return await get_user_info(workcode.strip())
    except AISupportRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/public/contract-assistant/contract-structure")
async def public_contract_structure(requestid: str = Query(..., min_length=1)):
    try:
        return await get_contract_structure_data(requestid.strip())
    except AISupportRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/public/contract-assistant/validate")
async def public_contract_validate(requestid: str = Query(..., min_length=1)):
    """Load the contract server-side and infer from its risk node in a fresh copy."""
    try:
        return await validate_contract(requestid)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AISupportRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
