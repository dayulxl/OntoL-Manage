"""MCP 服务器配置 — 多服务器定义加载（JSON/环境变量/DB）。"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any

from common.utils.logger import get_logger

logger = get_logger(__name__)

# ── 默认配置文件路径 ──
DEFAULT_CONFIG_PATH = Path("config/mcp_servers.json")


# =========================================================================
# 连接类型
# =========================================================================

@dataclass
class SSEConnection:
    """SSE 连接 (Server-Sent Events) — 最常用远程 MCP 服务器连接方式。"""
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    timeout: float = 30.0
    sse_read_timeout: float = 300.0  # 5 min 流式读取


@dataclass
class StdioConnection:
    """Stdio 连接 — 本地命令行 MCP 服务器。"""
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    cwd: str | None = None


@dataclass
class StreamableHttpConnection:
    """Streamable HTTP 连接。"""
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    timeout: float = 30.0


# ── 连接联合类型 ──
Connection = SSEConnection | StdioConnection | StreamableHttpConnection


# =========================================================================
# 服务器配置
# =========================================================================

@dataclass
class MCPServerConfig:
    """单个 MCP 服务器的完整配置。"""
    name: str                              # 唯一标识名
    transport: str = "sse"                 # sse | stdio | streamable_http
    enabled: bool = True                   # 是否启用

    # SSE / HTTP
    url: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    timeout: float = 30.0

    # Stdio
    command: str = ""
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    cwd: str | None = None

    # 工具过滤
    tool_whitelist: list[str] | None = None   # 仅加载这些工具
    tool_blacklist: list[str] | None = None   # 排除这些工具
    tool_name_prefix: bool = True             # 工具名前加 server name 前缀

    # 生命周期
    sse_read_timeout: float = 300.0
    max_retries: int = 3
    retry_delay: float = 1.0

    def to_connection(self) -> dict[str, Any]:
        """转为 langchain-mcp-adapters 当前版本要求的连接字典。"""
        if self.transport == "stdio":
            return {
                "transport": "stdio",
                "command": self.command,
                "args": self.args,
                "env": self.env,
                "cwd": self.cwd,
            }
        elif self.transport == "streamable_http":
            return {
                "transport": "streamable_http",
                "url": self.url,
                "headers": self.headers,
                "timeout": timedelta(seconds=self.timeout),
                "sse_read_timeout": timedelta(seconds=self.sse_read_timeout),
            }
        if self.transport == "sse":
            return {
                "transport": "sse",
                "url": self.url,
                "headers": self.headers,
                "timeout": self.timeout,
                "sse_read_timeout": self.sse_read_timeout,
            }
        raise ValueError(f"不支持的 MCP 传输方式: {self.transport}")


# =========================================================================
# 配置加载器
# =========================================================================

def load_mcp_config(path: str | Path = DEFAULT_CONFIG_PATH) -> dict[str, MCPServerConfig]:
    """从 JSON 配置文件加载 MCP 服务器列表。

    配置格式 (mcp_servers.json):
    {
      "servers": {
        "knowledge-base": {
          "transport": "sse",
          "url": "http://localhost:3001/sse",
          "enabled": true,
          "tool_name_prefix": true
        },
        "local-runner": {
          "transport": "stdio",
          "command": "python",
          "args": ["-m", "my_mcp_server"],
          "enabled": true
        }
      }
    }
    """
    path = Path(path)
    if not path.exists():
        logger.warning("MCP config not found: %s, returning empty", path)
        return {}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        logger.error("Failed to read MCP config %s: %s", path, e)
        return {}

    servers: dict[str, MCPServerConfig] = {}
    raw = data.get("servers", data)  # 支持 {"servers": {...}} 或直接 {...}

    for name, cfg in raw.items():
        if isinstance(cfg, dict):
            servers[name] = MCPServerConfig(
                name=name,
                transport=cfg.get("transport", "sse"),
                enabled=cfg.get("enabled", True),
                url=cfg.get("url", ""),
                headers=cfg.get("headers", {}),
                timeout=cfg.get("timeout", 30.0),
                command=cfg.get("command", ""),
                args=cfg.get("args", []),
                env=cfg.get("env", {}),
                cwd=cfg.get("cwd"),
                tool_whitelist=cfg.get("tool_whitelist"),
                tool_blacklist=cfg.get("tool_blacklist"),
                tool_name_prefix=cfg.get("tool_name_prefix", True),
                sse_read_timeout=cfg.get("sse_read_timeout", 300.0),
                max_retries=cfg.get("max_retries", 3),
                retry_delay=cfg.get("retry_delay", 1.0),
            )

    logger.info("Loaded %d MCP server configs from %s", len(servers), path)
    return servers


def load_mcp_config_from_env() -> dict[str, MCPServerConfig]:
    """从环境变量加载单个 MCP 服务器（快速启动用）。

    环境变量:
        MCP_SERVER_NAME     — 服务器名 (默认 "default")
        MCP_TRANSPORT       — sse | stdio | streamable_http (默认 "sse")
        MCP_URL             — 远程地址
        MCP_COMMAND         — stdio 命令
        MCP_ARGS            — stdio 参数（逗号分隔）
    """
    name = os.getenv("MCP_SERVER_NAME", "default")
    transport = os.getenv("MCP_TRANSPORT", "sse")

    cfg = MCPServerConfig(
        name=name,
        transport=transport,
        url=os.getenv("MCP_URL", ""),
        command=os.getenv("MCP_COMMAND", ""),
        args=[a.strip() for a in os.getenv("MCP_ARGS", "").split(",") if a.strip()],
        headers={"Authorization": f"Bearer {os.getenv('MCP_API_KEY', '')}"} if os.getenv("MCP_API_KEY") else {},
    )

    if not cfg.url and not cfg.command:
        return {}

    logger.info("MCP server '%s' loaded from env (transport=%s)", name, transport)
    return {name: cfg}
