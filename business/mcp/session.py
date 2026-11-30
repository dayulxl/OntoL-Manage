"""MCP 会话管理 — SSE/Stdio/HTTP 连接的建立与生命周期。

基于 langchain_mcp_adapters.sessions.create_session 封装，加入:
- 重试 + 超时
- 结构化日志
- 自动清理

使用方式:
    from business.mcp.session import SessionManager

    manager = SessionManager(config)
    async with manager.connect() as session:
        tools = await load_mcp_tools(session)
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from common.utils.logger import get_logger

logger = get_logger(__name__)


class SessionManager:
    """MCP 会话管理器 — 统一管理连接生命周期。

    封装 langchain_mcp_adapters 的 create_session，
    加入重试逻辑和配置化超时。
    """

    def __init__(self, connection, *, max_retries: int = 3, retry_delay: float = 1.0, timeout_seconds: float = 30.0):
        self._connection = connection
        self._max_retries = max_retries
        self._retry_delay = retry_delay
        self._timeout_seconds = timeout_seconds

    @asynccontextmanager
    async def connect(self):
        """建立 MCP 会话，自动重试，退出时自动关闭。

        Yields:
            mcp.client.session.ClientSession
        """
        from langchain_mcp_adapters.sessions import create_session

        last_error: Exception | None = None
        for attempt in range(1, self._max_retries + 1):
            try:
                logger.info("MCP session attempt %d/%d ...", attempt, self._max_retries)
                session_context = create_session(self._connection)
                session = None
                entered = False
                try:
                    async with asyncio.timeout(self._timeout_seconds):
                        session = await session_context.__aenter__()
                        entered = True
                        # Warm-up: 初始化会话
                        await session.initialize()
                    logger.info("MCP session established")
                    yield session
                finally:
                    if entered:
                        await session_context.__aexit__(None, None, None)
                return  # 正常退出
            except Exception as e:
                last_error = e
                logger.warning("MCP session attempt %d failed: %s", attempt, e)
                if attempt < self._max_retries:
                    delay = self._retry_delay * attempt
                    logger.info("Retrying MCP session in %.1fs ...", delay)
                    await asyncio.sleep(delay)

        raise ConnectionError(f"Failed to establish MCP session after {self._max_retries} attempts") from last_error


@asynccontextmanager
async def sse_session(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 30.0,
    sse_read_timeout: float = 300.0,
    max_retries: int = 3,
    retry_delay: float = 1.0,
) -> AsyncIterator:
    """SSE 连接的便捷入口。

    Usage:
        async with sse_session("http://localhost:3001/sse") as session:
            tools = await load_mcp_tools(session)
    """
    connection = {
        "transport": "sse",
        "url": url,
        "headers": headers or {},
        "timeout": timeout,
        "sse_read_timeout": sse_read_timeout,
    }
    manager = SessionManager(connection, max_retries=max_retries, retry_delay=retry_delay, timeout_seconds=timeout)
    async with manager.connect() as session:
        yield session


@asynccontextmanager
async def stdio_session(
    command: str,
    *,
    args: list[str] | None = None,
    env: dict[str, str] | None = None,
    cwd: str | None = None,
    max_retries: int = 3,
    retry_delay: float = 1.0,
) -> AsyncIterator:
    """Stdio 连接的便捷入口。

    Usage:
        async with stdio_session("python", args=["-m", "my_server"]) as session:
            tools = await load_mcp_tools(session)
    """
    connection = {
        "transport": "stdio",
        "command": command,
        "args": args or [],
        "env": env or {},
        "cwd": cwd,
    }
    manager = SessionManager(connection, max_retries=max_retries, retry_delay=retry_delay)
    async with manager.connect() as session:
        yield session
