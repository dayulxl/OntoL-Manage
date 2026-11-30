"""MCP 多服务器客户端 — 统一连接管理 → 加载 tools/resources/prompts。

核心入口: create_client() 一行连接全部 MCP 服务器。

使用方式:
    client = await create_client()
    tools = client.get_tools()        # → list[BaseTool]
    prompts = client.get_prompts()    # → list[dict]
    resources = client.get_resources() # → list[dict]
"""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack
from typing import Any

from langchain_core.tools import BaseTool

from common.utils.logger import get_logger

from .config import (
    MCPServerConfig,
    load_mcp_config,
    load_mcp_config_from_env,
)
from .session import SessionManager
from .tools import load_tools as _load_tools

logger = get_logger(__name__)


class MCPClient:
    """多服务器 MCP 客户端 — 统一连接生命周期管理。

    封装多个 MCP 服务器的连接、工具加载和优雅关闭。
    """

    def __init__(self, servers: dict[str, MCPServerConfig]):
        self._servers = servers
        self._sessions: dict[str, Any] = {}
        self._tools: list[BaseTool] = []
        self._resources: list[dict] = []
        self._prompts: list[dict] = []
        self._exit_stack = AsyncExitStack()
        self._connected = False

    # ── 属性 ──

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def server_names(self) -> list[str]:
        return list(self._servers.keys())

    @property
    def session_count(self) -> int:
        return len(self._sessions)

    # ── 连接 ──

    async def connect(self) -> None:
        """连接到所有启用的 MCP 服务器。"""
        if self._connected:
            return

        enabled = {k: v for k, v in self._servers.items() if v.enabled}
        if not enabled:
            logger.info("No enabled MCP servers to connect")
            self._connected = True
            return

        logger.info("Connecting to %d MCP server(s): %s", len(enabled), list(enabled.keys()))

        for name, cfg in enabled.items():
            conn = cfg.to_connection()
            manager = SessionManager(
                conn,
                max_retries=cfg.max_retries,
                retry_delay=cfg.retry_delay,
                timeout_seconds=cfg.timeout,
            )
            try:
                session_ctx = manager.connect()
                session = await self._exit_stack.enter_async_context(session_ctx)

                self._sessions[name] = session

                # 加载工具
                tools = await asyncio.wait_for(
                    _load_tools(
                        session,
                        server_name=name,
                        tool_name_prefix=cfg.tool_name_prefix,
                        whitelist=cfg.tool_whitelist,
                        blacklist=cfg.tool_blacklist,
                    ),
                    timeout=cfg.timeout,
                )
                self._tools.extend(tools)

                # 加载资源
                from .resources import load_resources

                res = await asyncio.wait_for(load_resources(session, server_name=name), timeout=cfg.timeout)
                self._resources.extend(res)

                # 加载提示词
                from .prompts import load_prompts

                prompts = await asyncio.wait_for(load_prompts(session, server_name=name), timeout=cfg.timeout)
                self._prompts.extend(prompts)

            except Exception as e:
                logger.error("Failed to connect MCP server '%s': %s", name, e)

        self._connected = True
        logger.info(
            "MCP client connected: %d sessions, %d tools, %d resources, %d prompts",
            self.session_count,
            len(self._tools),
            len(self._resources),
            len(self._prompts),
        )

    async def disconnect(self) -> None:
        """关闭所有 MCP 连接，释放资源。"""
        if not self._connected:
            return
        logger.info("Disconnecting MCP client (%d sessions) ...", self.session_count)
        await self._exit_stack.aclose()
        self._sessions.clear()
        self._tools.clear()
        self._resources.clear()
        self._prompts.clear()
        self._connected = False

    # ── 获取 ──

    def get_tools(self) -> list[BaseTool]:
        """获取所有 MCP 服务器的 LangChain 工具合并列表。"""
        return list(self._tools)

    def get_resources(self) -> list[dict]:
        """获取所有 MCP 服务器的资源列表。"""
        return list(self._resources)

    def get_prompts(self) -> list[dict]:
        """获取所有 MCP 服务器的提示词模板列表。"""
        return list(self._prompts)

    def get_session(self, server_name: str):
        """获取指定服务器的会话，不存在返回 None。"""
        return self._sessions.get(server_name)

    # ── 上下文管理器 ──

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, *args):
        await self.disconnect()


# =========================================================================
# 工厂函数
# =========================================================================


async def create_client(config_path: str | None = None) -> MCPClient:
    """创建并连接 MCP 多服务器客户端。

    加载顺序: 配置文件 > 环境变量（合并，配置文件优先）。

    Args:
        config_path: MCP 配置文件路径（JSON），None=默认路径 + 环境变量兜底

    Returns:
        已连接的 MCPClient 实例
    """
    # 1. 从配置文件加载
    servers: dict[str, MCPServerConfig] = {}
    if config_path:
        servers = load_mcp_config(config_path)
    elif __import__("pathlib").Path("config/mcp_servers.json").exists():
        servers = load_mcp_config("config/mcp_servers.json")

    # 2. 运营台登记的服务优先于静态 JSON，同名项会覆盖静态配置。
    try:
        from .management_service import load_managed_server_configs

        servers.update(await asyncio.to_thread(load_managed_server_configs))
    except Exception as exc:
        logger.debug("Managed MCP configuration unavailable: %s", exc)

    # 3. 环境变量兜底（不会覆盖同名配置）
    env_servers = load_mcp_config_from_env()
    for name, cfg in env_servers.items():
        if name not in servers:
            servers[name] = cfg

    # 4. 连接
    client = MCPClient(servers)
    await client.connect()
    return client


async def create_agent_tool_client(native_tools: list[BaseTool]) -> tuple[MCPClient | None, list[BaseTool]]:
    """创建一次 Agent 运行专用的 MCP 客户端，并阻断任何工具名冲突。

    调用方必须在 Agent 流结束的 ``finally`` 块中关闭返回的客户端，避免
    Stdio 子进程和流式连接泄漏。
    """
    try:
        client = await create_client()
    except Exception as exc:
        logger.warning("MCP client unavailable; continuing with native tools: %s", exc)
        return None, []

    native_names = {tool.name for tool in native_tools}
    allowed: list[BaseTool] = []
    used_names = set(native_names)
    for tool in client.get_tools():
        if tool.name in used_names:
            logger.error("MCP tool '%s' rejected because its name conflicts with an existing tool", tool.name)
            continue
        used_names.add(tool.name)
        allowed.append(tool)
    if not allowed:
        await client.disconnect()
        return None, []
    return client, allowed
