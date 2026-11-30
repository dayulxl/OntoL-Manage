"""Independent API source configuration and parameter resolution for graph nodes."""

import json
import re

from business.datamanage.dynamic_api_executor import execute_dynamic_api
from business.ontology.system_fields import field_value


_PARAM_RE = re.compile(r":([a-zA-Z_\u4e00-\u9fff][a-zA-Z0-9_\u4e00-\u9fff]*)")


def _resolve_params(value, props: dict):
    if isinstance(value, dict):
        return {key: _resolve_params(item, props) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve_params(item, props) for item in value]
    if not isinstance(value, str):
        return value

    exact = _PARAM_RE.fullmatch(value)
    if exact:
        key = exact.group(1)
        if key not in props:
            raise ValueError(f"动态接口缺少节点参数: {key}")
        return props[key]

    def replace(match):
        key = match.group(1)
        if key not in props:
            raise ValueError(f"动态接口缺少节点参数: {key}")
        return str(props[key])

    return _PARAM_RE.sub(replace, value)


async def query_api_dynamic_source(props: dict) -> tuple[list, dict | None] | None:
    """Run the API configured in ontoL_api_dynamic_source and return rows/mapping."""
    raw = field_value(props, "api_dynamic_source")
    if raw is None or raw == "":
        return None
    config = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(config, dict):
        raise ValueError("api_dynamic_source 配置必须是 JSON 对象")
    source = config.get("api_source")
    if not isinstance(source, dict) or not str(source.get("api_code") or "").strip():
        raise ValueError("api_dynamic_source.api_source.api_code 不能为空")
    mapping = config.get("props") if "props" in config else None
    if mapping is not None and not isinstance(mapping, dict):
        raise ValueError("api_dynamic_source.props 必须是对象")

    params = source.get("api_params")
    api_sim = props.get("api_sim")
    if params not in (None, "") and api_sim not in (None, ""):
        raise ValueError("api_source.api_params 与节点 api_sim 不能同时配置")
    if params in (None, ""):
        params = api_sim or ""
    if isinstance(params, str) and params.strip().startswith(("{", "[")):
        params = json.loads(params)
    if not isinstance(params, (dict, str)):
        raise ValueError("api_source.api_params 或 api_sim 必须是 JSON 对象或参数字符串")
    resolved = _resolve_params(params, props)
    rows = await execute_dynamic_api(str(source["api_code"]).strip(), resolved)
    if not isinstance(rows, list):
        raise ValueError("动态接口响应必须是 JSON 数组")
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError("动态接口响应数组的每一项必须是 JSON 对象")
    return rows, mapping
