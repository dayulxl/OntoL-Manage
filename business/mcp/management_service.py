"""MCP 服务注册、发现、授权与审计。"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import socket
import time
from dataclasses import asdict, is_dataclass
from typing import Any
from urllib.parse import parse_qsl, urlparse

from business.tool.uuid_gen import new_id
from config.settings import get_settings
from infrastructure.db import mcp_repo

from .config import MCPServerConfig
from .crypto import decrypt, encrypt
from .session import SessionManager

_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{1,63}$")
_TRANSPORTS = {"sse", "streamable_http", "stdio"}
_SENSITIVE = re.compile(r"(authorization|token|secret|password|api[_-]?key|cookie)", re.I)
_BEARER = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.I)
_URL_CREDENTIALS = re.compile(r"(https?://)[^/@\s:]+:[^/@\s]+@", re.I)
_SENSITIVE_ARGUMENT = re.compile(
    r"(?:^|[-_])(?:authorization|token|secret|password|api[_-]?key|cookie)(?:=|:|$)|\bBearer\s+",
    re.I,
)


class MCPManagementError(ValueError):
    """对外可安全展示的 MCP 管理错误。"""


def _json(value: Any, default: Any) -> Any:
    if value in (None, ""):
        return default
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return default
    return value


def _encode(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _cipher(value: dict[str, str]) -> str:
    return encrypt(_encode(value)) if value else ""


def _decipher(value: str) -> dict[str, str]:
    if not value:
        return {}
    try:
        parsed = _json(decrypt(value), {})
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _redact_details(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key): "[REDACTED]" if _SENSITIVE.search(str(key)) else _redact_details(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_details(item) for item in value]
    if isinstance(value, str):
        return _redact_text(value)
    return value


def _redact_text(value: str) -> str:
    value = _BEARER.sub("Bearer [REDACTED]", value)
    return _URL_CREDENTIALS.sub(r"\1[REDACTED]@", value)


def _validate_endpoint(endpoint: str) -> None:
    parsed = urlparse(endpoint)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise MCPManagementError("远程 MCP 地址必须是有效的 HTTP 或 HTTPS 地址")
    if parsed.username or parsed.password:
        raise MCPManagementError("连接凭据必须填写在请求头中，地址中不能包含用户名或密码")
    if any(_SENSITIVE.search(key) for key, _ in parse_qsl(parsed.query, keep_blank_values=True)):
        raise MCPManagementError("连接地址不能在查询参数中携带凭据")
    if get_settings().mcp_allow_private_network:
        return
    host = parsed.hostname
    if host.lower() == "localhost" or host.lower().endswith(".localhost"):
        raise MCPManagementError("生产环境禁止连接私网、回环或保留地址")
    try:
        addresses = {ipaddress.ip_address(host)}
    except ValueError:
        try:
            addresses = {ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(host, None)}
        except socket.gaierror:
            # DNS 暂不可用时留给连接阶段处理；不要把解析失败误判成安全地址。
            return
    if any(
        address.is_private or address.is_loopback or address.is_link_local or address.is_reserved
        for address in addresses
    ):
        raise MCPManagementError("生产环境禁止连接私网、回环或保留地址")


def _validate_stdio(command: str, working_directory: str) -> None:
    settings = get_settings()
    if command not in settings.mcp_stdio_allowed_commands:
        raise MCPManagementError("该 Stdio 命令未在 MCP_STDIO_ALLOWED_COMMANDS 白名单中")
    if working_directory and working_directory not in settings.mcp_stdio_allowed_workdirs:
        raise MCPManagementError("该 Stdio 工作目录未在 MCP_STDIO_ALLOWED_WORKDIRS 白名单中")


def _validate_args(args: Any) -> list[str]:
    """仅接收普通命令参数，凭据必须存入加密的 env 字段。"""
    if not isinstance(args, list) or not all(isinstance(item, str) for item in args):
        raise ValueError("args 必须是字符串数组")
    if any(_SENSITIVE_ARGUMENT.search(item) for item in args):
        raise MCPManagementError("命令参数不能携带凭据，请使用环境变量配置")
    return args


def _public(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    result = dict(row)
    result.pop("headers_cipher", None)
    result.pop("env_cipher", None)
    for key in ("args_json", "tool_whitelist_json", "tool_blacklist_json"):
        result[key.removesuffix("_json")] = _json(result.pop(key, ""), [] if key != "args_json" else [])
    result["headers_configured"] = bool(row.get("headers_cipher"))
    result["env_configured"] = bool(row.get("env_cipher"))
    result["endpoint"] = _redact_text(str(result.get("endpoint") or ""))
    result["last_error"] = _redact_text(str(result.get("last_error") or ""))
    result["enabled"] = bool(row.get("enabled"))
    result["tool_name_prefix"] = bool(row.get("tool_name_prefix", 1))
    result["discovery_completed"] = bool(row.get("discovery_completed"))
    return result


def _validate(data: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    merged = dict(existing or {})
    merged.update({key: value for key, value in data.items() if value is not None})
    name = str(merged.get("name", "")).strip()
    transport = str(merged.get("transport", "sse")).strip()
    if not _NAME.fullmatch(name):
        raise ValueError("服务标识需为 2-64 位字母开头的字母、数字、连字符或下划线")
    if transport not in _TRANSPORTS:
        raise ValueError("仅支持 SSE、Streamable HTTP 和 Stdio 传输")
    if transport == "stdio" and not str(merged.get("command", "")).strip():
        raise ValueError("Stdio 服务必须填写启动命令")
    if transport != "stdio" and not str(merged.get("endpoint", "")).strip():
        raise ValueError("远程 MCP 服务必须填写连接地址")
    if transport == "stdio":
        _validate_stdio(str(merged.get("command") or "").strip(), str(merged.get("working_directory") or "").strip())
    else:
        _validate_endpoint(str(merged.get("endpoint") or "").strip())
    for key in ("headers", "env"):
        value = data.get(key)
        if value is not None and not isinstance(value, dict):
            raise ValueError(f"{key} 必须是 JSON 对象")
    if "args" in data and data["args"] is not None:
        _validate_args(data["args"])
    if merged.get("tool_name_prefix") is False:
        raise ValueError("MCP 管理服务必须启用工具名前缀，以避免覆盖现有 Agent 工具")
    return merged


def list_servers() -> list[dict[str, Any]]:
    return [_public(row) for row in mcp_repo.list_servers()]


def get_server(server_id: str) -> dict[str, Any] | None:
    row = mcp_repo.get_server(server_id)
    if row and row.get("status") == "deleted":
        return None
    return _public(row)


def create_server(data: dict[str, Any], actor_id: str = "", actor_ip: str = "") -> dict[str, Any]:
    clean = _validate(data)
    existing = mcp_repo.get_server_by_name(str(clean["name"]).strip())
    if existing and existing.get("status") != "deleted":
        raise ValueError("服务标识已存在")
    server_id = str(existing["id"]) if existing else new_id()
    record = {
        "id": server_id,
        "name": str(clean["name"]).strip(),
        "description": str(clean.get("description") or ""),
        "transport": str(clean.get("transport") or "sse"),
        "endpoint": str(clean.get("endpoint") or ""),
        "command": str(clean.get("command") or ""),
        "args_json": _encode(_validate_args(clean.get("args") or [])),
        "headers_cipher": _cipher(clean.get("headers") or {}),
        "env_cipher": _cipher(clean.get("env") or {}),
        "working_directory": str(clean.get("working_directory") or ""),
        "timeout_seconds": max(1, min(int(clean.get("timeout_seconds") or 30), 600)),
        "retry_count": max(1, min(int(clean.get("retry_count") or 3), 10)),
        "retry_delay": max(0, min(float(clean.get("retry_delay") or 1), 60)),
        "enabled": int(bool(clean.get("enabled", True))),
        "status": "unknown",
        "tool_name_prefix": 1,
        "tool_whitelist_json": _encode(clean.get("tool_whitelist") or []),
        "tool_blacklist_json": _encode(clean.get("tool_blacklist") or []),
        "discovery_completed": 0,
        "deleted_at": "",
        "deleted_by": "",
    }
    if existing:
        mcp_repo.restore_server(server_id, record)
        _audit(
            server_id,
            "server_restored",
            "SUCCEEDED",
            "已恢复并重新登记 MCP 服务",
            actor_id,
            actor_ip,
            details={"transport": record["transport"]},
        )
    else:
        mcp_repo.create_server(record)
        _audit(
            server_id,
            "server_created",
            "SUCCEEDED",
            "已登记 MCP 服务",
            actor_id,
            actor_ip,
            details={"transport": record["transport"]},
        )
    return get_server(server_id) or {}


def update_server(server_id: str, data: dict[str, Any], actor_id: str = "", actor_ip: str = "") -> dict[str, Any]:
    existing = mcp_repo.get_server(server_id)
    if not existing:
        raise LookupError("MCP 服务不存在")
    clean = _validate(data, _public(existing) or {})
    name = str(clean["name"]).strip()
    duplicate = mcp_repo.get_server_by_name(name)
    if duplicate and duplicate["id"] != server_id:
        raise ValueError("服务标识已存在")
    allowed = {"name", "description", "transport", "endpoint", "command", "working_directory"}
    update = {
        key: str(data[key]).strip() if isinstance(data[key], str) else data[key]
        for key in allowed
        if key in data and data[key] is not None
    }
    for key, limit, caster in (("timeout_seconds", 600, int), ("retry_count", 10, int), ("retry_delay", 60, float)):
        if key in data and data[key] is not None:
            update[key] = max(0 if key == "retry_delay" else 1, min(caster(data[key]), limit))
    for key in ("enabled",):
        if key in data and data[key] is not None:
            update[key] = int(bool(data[key]))
    if data.get("args") is not None:
        update["args_json"] = _encode(_validate_args(data["args"]))
    if data.get("tool_whitelist") is not None:
        update["tool_whitelist_json"] = _encode(data["tool_whitelist"])
    if data.get("tool_blacklist") is not None:
        update["tool_blacklist_json"] = _encode(data["tool_blacklist"])
    for key, column in (("headers", "headers_cipher"), ("env", "env_cipher")):
        if data.get(key) is not None:
            update[column] = _cipher(data[key])
    connection_keys = {"transport", "endpoint", "command", "working_directory", "args", "headers", "env"}
    if connection_keys & data.keys():
        update["discovery_completed"] = 0
        mcp_repo.replace_tools(server_id, [])
    mcp_repo.update_server(server_id, update)
    _audit(server_id, "server_updated", "SUCCEEDED", "已更新 MCP 服务配置", actor_id, actor_ip)
    return get_server(server_id) or {}


def delete_server(server_id: str, actor_id: str = "", actor_ip: str = "") -> None:
    if not mcp_repo.get_server(server_id):
        raise LookupError("MCP 服务不存在")
    mcp_repo.archive_server(server_id, actor_id)
    _audit(server_id, "server_deleted", "SUCCEEDED", "已归档 MCP 服务", actor_id, actor_ip)


def list_tools(server_id: str) -> list[dict[str, Any]]:
    if not mcp_repo.get_server(server_id):
        raise LookupError("MCP 服务不存在")
    result = []
    for row in mcp_repo.list_tools(server_id):
        item = dict(row)
        item["enabled"] = bool(item.get("enabled"))
        item["input_schema"] = _json(item.pop("input_schema_json", ""), {})
        item["annotations"] = _json(item.pop("annotations_json", ""), {})
        result.append(item)
    return result


def set_tool_enabled(server_id: str, tool_id: str, enabled: bool, actor_id: str = "", actor_ip: str = "") -> None:
    if not mcp_repo.set_tool_enabled(server_id, tool_id, enabled):
        raise LookupError("工具不存在")
    _audit(
        server_id,
        "tool_authorization_changed",
        "SUCCEEDED",
        "已授权工具" if enabled else "已撤销工具授权",
        actor_id,
        actor_ip,
        details={"tool_id": tool_id},
    )


def get_summary() -> dict[str, int]:
    return mcp_repo.summary()


def list_audit(server_id: str, limit: int = 100) -> list[dict[str, Any]]:
    if not mcp_repo.get_server(server_id):
        raise LookupError("MCP 服务不存在")
    rows = mcp_repo.list_audit(server_id, max(1, min(limit, 200)))
    for row in rows:
        row["details"] = _redact_details(_json(row.pop("details_json", ""), {}))
    return rows


def _config_from_row(row: dict[str, Any], apply_tool_policy: bool = True) -> MCPServerConfig:
    whitelist = _json(row.get("tool_whitelist_json"), [])
    blacklist = _json(row.get("tool_blacklist_json"), [])
    effective_whitelist: list[str] | None = whitelist or None
    if apply_tool_policy:
        # 未经过一次成功发现前，不允许远端工具进入 Agent；空列表是明确拒绝全部。
        effective_whitelist = []
    if apply_tool_policy and bool(row.get("discovery_completed")):
        enabled = set(mcp_repo.list_enabled_tool_names(row["id"]))
        if whitelist:
            effective_whitelist = [name for name in whitelist if name in enabled]
        else:
            effective_whitelist = sorted(enabled)
    return MCPServerConfig(
        name=row["name"],
        transport=row["transport"],
        enabled=bool(row["enabled"]),
        url=row.get("endpoint") or "",
        headers=_decipher(row.get("headers_cipher") or ""),
        timeout=float(row.get("timeout_seconds") or 30),
        command=row.get("command") or "",
        args=_json(row.get("args_json"), []),
        env=_decipher(row.get("env_cipher") or ""),
        cwd=row.get("working_directory") or None,
        tool_whitelist=effective_whitelist,
        tool_blacklist=blacklist or None,
        tool_name_prefix=bool(row.get("tool_name_prefix", 1)),
        max_retries=int(row.get("retry_count") or 3),
        retry_delay=float(row.get("retry_delay") or 1),
    )


def load_managed_server_configs() -> dict[str, MCPServerConfig]:
    """返回所有未归档登记项；禁用项也必须覆盖同名静态配置。"""
    return {row["name"]: _config_from_row(row) for row in mcp_repo.list_managed_servers()}


def load_enabled_server_configs() -> dict[str, MCPServerConfig]:
    return {name: cfg for name, cfg in load_managed_server_configs().items() if cfg.enabled}


def has_runnable_server() -> bool:
    return any(config.enabled for config in load_managed_server_configs().values())


def _plain(value: Any) -> Any:
    if is_dataclass(value):
        return asdict(value)
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if hasattr(value, "dict"):
        return value.dict()
    return value


async def discover_tools(server_id: str, actor_id: str = "", actor_ip: str = "") -> dict[str, Any]:
    row = mcp_repo.get_server(server_id)
    if not row:
        raise LookupError("MCP 服务不存在")
    started = time.perf_counter()
    try:
        cfg = _config_from_row(row, apply_tool_policy=False)
        manager = SessionManager(
            cfg.to_connection(),
            max_retries=cfg.max_retries,
            retry_delay=cfg.retry_delay,
            timeout_seconds=cfg.timeout,
        )
        async with manager.connect() as session:
            response = await asyncio.wait_for(session.list_tools(), timeout=cfg.timeout)
            raw_tools = list(getattr(response, "tools", response or []))
        current_enabled = {tool["name"]: bool(tool["enabled"]) for tool in mcp_repo.list_tools(server_id)}
        tools = []
        for raw in raw_tools:
            tool = _plain(raw)
            if not isinstance(tool, dict):
                tool = {"name": str(getattr(raw, "name", "")), "description": str(getattr(raw, "description", ""))}
            name = str(tool.get("name") or "").strip()
            if not name:
                continue
            tools.append(
                {
                    "id": new_id(),
                    "name": name,
                    "description": str(tool.get("description") or ""),
                    "input_schema_json": _encode(tool.get("inputSchema", tool.get("input_schema", {})) or {}),
                    "annotations_json": _encode(tool.get("annotations", {}) or {}),
                    "enabled": int(current_enabled.get(name, False)),
                }
            )
        mcp_repo.replace_tools(server_id, tools)
        mcp_repo.update_server(server_id, {"status": "healthy", "last_error": "", "discovery_completed": 1})
        from infrastructure.db.db_driver import get_driver

        get_driver().execute_sync(
            "UPDATE ontol_mcp_server SET last_checked_at=datetime('now') WHERE id=?", (server_id,)
        )
        duration = int((time.perf_counter() - started) * 1000)
        _audit(
            server_id,
            "tool_discovery",
            "SUCCEEDED",
            f"发现 {len(tools)} 个工具",
            actor_id,
            actor_ip,
            duration,
            {"tool_count": len(tools)},
        )
        return {"tool_count": len(tools), "duration_ms": duration}
    except Exception as exc:
        duration = int((time.perf_counter() - started) * 1000)
        message = _redact_text(str(exc))[:1000]
        mcp_repo.update_server(server_id, {"status": "unhealthy", "last_error": message})
        from infrastructure.db.db_driver import get_driver

        get_driver().execute_sync(
            "UPDATE ontol_mcp_server SET last_checked_at=datetime('now') WHERE id=?", (server_id,)
        )
        _audit(server_id, "tool_discovery", "FAILED", "工具发现失败", actor_id, actor_ip, duration, {"error": message})
        raise MCPManagementError("MCP 服务连接或工具发现失败，请查看已脱敏审计记录") from exc


async def test_connection(server_id: str, actor_id: str = "", actor_ip: str = "") -> dict[str, Any]:
    """测试协议握手；同时发现工具，使目录和真实服务保持一致。"""
    return await discover_tools(server_id, actor_id, actor_ip)


def _audit(
    server_id: str,
    action: str,
    status: str,
    message: str,
    actor_id: str = "",
    actor_ip: str = "",
    duration_ms: int = 0,
    details: Any = None,
) -> None:
    mcp_repo.add_audit(
        {
            "id": new_id(),
            "server_id": server_id,
            "actor_id": actor_id,
            "actor_ip": actor_ip,
            "action": action,
            "status": status,
            "message": message[:500],
            "duration_ms": duration_ms,
            "details_json": _encode(_redact_details(details or {})),
        }
    )
