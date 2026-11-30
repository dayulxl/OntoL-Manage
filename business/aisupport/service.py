"""测试环境 AISupport 接口的受限只读客户端。"""

from typing import Any

import httpx

from config.settings import get_settings


class AISupportRequestError(RuntimeError):
    """AISupport 服务不可用或返回无效数据。"""


async def _get(path: str, params: dict[str, str]) -> dict[str, Any]:
    base_url = get_settings().aisupport_base_url.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0), follow_redirects=False, trust_env=False) as client:
            response = await client.get(f"{base_url}{path}", params=params)
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise AISupportRequestError(f"AISupport 接口请求失败：{exc}") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise AISupportRequestError("AISupport 接口返回了非 JSON 数据") from exc
    if not isinstance(payload, dict):
        raise AISupportRequestError("AISupport 接口返回格式错误")
    return payload


async def get_user_info(workcode: str) -> dict[str, Any]:
    """根据工号获取人员与部门信息。"""
    return await _get("/api/aisupport/userInfo", {"workcode": workcode})


async def get_contract_structure_data(requestid: str) -> dict[str, Any]:
    """根据流程 ID 获取合同结构化字段。"""
    return await _get("/api/aisupport/contractStructureData", {"requestid": requestid})
