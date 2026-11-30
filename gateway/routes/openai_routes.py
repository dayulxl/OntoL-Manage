"""对外图工具接口路由 — DeepSeek harness 调试底座。

薄路由层：只做请求模型绑定 + 委托给 business/deepseek_harness_api 服务类，
业务逻辑全部收敛在 business/deepseek_harness_api/ 域内。

4 个端点（复用 /api_chat Agent 的 4 个图工具）：
  POST /v1/search        — 精准搜图
  POST /v1/fuzzy-search  — 模糊搜图
  POST /v1/expand        — 下游展开
  POST /v1/reason        — 过滤 → 推理（核心）

鉴权：独立 API Key 或有效系统 Bearer JWT。
"""
import hmac

from fastapi import APIRouter, Depends, HTTPException, Request

from business.deepseek_harness_api import (
    DeepseekHarnessService,
    ExpandRequest,
    ReasonRequest,
    SearchRequest,
)
from config.settings import get_settings
from gateway.middleware.auth import get_active_request_identity


async def require_harness_access(request: Request) -> None:
    configured_key = get_settings().harness_api_key
    supplied_key = request.headers.get("X-Ontol-API-Key", "")
    if configured_key and supplied_key and hmac.compare_digest(
        supplied_key.encode("utf-8"), configured_key.encode("utf-8")
    ):
        return
    authorization = request.headers.get("Authorization", "")
    if authorization.startswith("Bearer ") and authorization[7:].strip() and await get_active_request_identity(request):
        return
    raise HTTPException(status_code=401, detail="需要有效的图接口密钥或登录凭证")


router = APIRouter(tags=["DeepSeek Harness"], dependencies=[Depends(require_harness_access)])

# 服务单例 — 路由层薄委托
_service = DeepseekHarnessService()


@router.post("/search")
async def search(body: SearchRequest):
    """精准搜图。"""
    return await _service.search(body.keyword)


@router.post("/fuzzy-search")
async def fuzzy_search(body: SearchRequest):
    """模糊搜图。"""
    return await _service.fuzzy_search(body.keyword)


@router.post("/expand")
async def expand(body: ExpandRequest):
    """下游展开。"""
    return await _service.expand(body.node_id)


@router.post("/reason")
async def reason(body: ReasonRequest):
    """过滤 → 推理。"""
    return await _service.reason(body)
