"""
动态接口执行器 — 通用 HTTP 驱动
================================
根据动态接口编码找到 `/dynamic-api-manager` 页配置的接口（ontol_dynamic_api），按其
`dynamic_api_classpath`(url) + `request_type`(请求方式) + `content_type`(数据格式) 发起
HTTP 请求，返回结果行。

职责边界（强制）：
- 本模块负责「动态接口的通用 HTTP 驱动」，是全系统唯一的动态接口调用入口。
- api_dynamic_source 调用本执行器，不感知 HTTP 细节。

与 datasource_executor.py 的区别：
- db_source  → SQL 驱动（sqlite/mysql/memgraph/oracle），按数据源类型路由
- api_source → HTTP 驱动（GET/POST + content_type），按接口配置发起请求
"""
import asyncio
import json
import urllib.request
from urllib.parse import urlencode

from infrastructure.db.dynamic_api_repo import get_dynamic_api_by_code

# 请求方式编码（ontol_dynamic_api.request_type）：00=GET 01=POST
_REQUEST_TYPE_GET = "00"
_REQUEST_TYPE_POST = "01"
# 数据格式编码（ontol_dynamic_api.content_type）→ Content-Type 请求头
_CONTENT_TYPE_MAP = {
    "00": "application/json",
    "01": "application/x-www-form-urlencoded",
    "02": "multipart/form-data",
    "03": "text/plain",
}


async def execute_dynamic_api(api_code: str, resolved_params: str | dict) -> list:
    """根据动态接口 code 调用外部 HTTP 接口，返回结果行（响应 JSON 数组）。

    :param api_code: 动态接口业务编码（ontol_dynamic_api.code）
    :param resolved_params: 已替换占位符的参数；字典按接口请求方式编码
    :return: 响应 JSON 数组（list[dict]，每行键=响应字段名）
    :raises ValueError: 接口不存在 / 缺少 url 地址 / 响应不是 JSON 数组
    """
    # 查动态接口配置（按 code）
    api = get_dynamic_api_by_code(api_code)
    if api is None:
        raise ValueError(f"动态接口 code 不存在: {api_code}")

    # url 地址 + 请求方式 + 数据格式 + 超时
    url = (api.get("dynamic_api_classpath") or "").strip()
    if not url:
        raise ValueError(f"动态接口 {api_code} 缺少 url 地址(dynamic_api_classpath)")
    request_type = api.get("request_type") or _REQUEST_TYPE_GET
    content_type = api.get("content_type") or "00"
    timeout_ms = api.get("dynamic_api_timeout_ms") or 30000

    # 同步 urllib 请求丢到线程池，避免阻塞推理机事件循环
    if request_type == _REQUEST_TYPE_POST:
        return await asyncio.to_thread(_http_post, url, resolved_params, content_type, timeout_ms)
    return await asyncio.to_thread(_http_get, url, resolved_params, timeout_ms)


def _parse_json_rows(text: str) -> list:
    """解析响应体为 JSON 数组。对方接口常见两种格式：① 裸数组 [...] ② 包裹格式 {"code":200,"data":[...]}。

    响应不是数组也不含 data 数组则抛异常（直面问题，由调用方报错并阻断节点）。
    """
    body = json.loads(text)
    if isinstance(body, list):
        return body
    # 包裹格式（对方 InterBase 通用接口）：{"code":200,"data":[...]} → 取 data 字段
    if isinstance(body, dict) and isinstance(body.get("data"), list):
        return body["data"]
    raise ValueError(f"动态接口响应不是 JSON 数组: {str(text)[:200]}")


def _http_get(url: str, resolved_params: str | dict, timeout_ms: int) -> list:
    """GET 请求：resolved_params 拼到 url 作 query string，响应 JSON 数组 → rows。"""
    # 参数串拼成 query string（url 已含 ? 则用 & 拼接）
    if isinstance(resolved_params, dict):
        resolved_params = urlencode(resolved_params, doseq=True)
    full_url = url
    if resolved_params and str(resolved_params).strip():
        sep = "&" if "?" in url else "?"
        full_url = f"{url}{sep}{resolved_params}"
    req = urllib.request.Request(full_url)
    with urllib.request.urlopen(req, timeout=timeout_ms / 1000) as resp:
        return _parse_json_rows(resp.read().decode("utf-8"))


def _http_post(url: str, body_str: str | dict, content_type: str, timeout_ms: int) -> list:
    """POST 请求：resolved_params 作 body，按 content_type 设 Content-Type，响应 JSON 数组 → rows。"""
    if isinstance(body_str, dict):
        body_str = (urlencode(body_str, doseq=True) if content_type == "01"
                    else json.dumps(body_str, ensure_ascii=False))
    req = urllib.request.Request(
        url,
        data=(body_str or "").encode("utf-8"),
        method="POST",
    )
    req.add_header("Content-Type", _CONTENT_TYPE_MAP.get(content_type, _CONTENT_TYPE_MAP["00"]))
    with urllib.request.urlopen(req, timeout=timeout_ms / 1000) as resp:
        return _parse_json_rows(resp.read().decode("utf-8"))
