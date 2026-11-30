"""MCP 工具适配 — MCP tool → LangChain BaseTool 转换。

对 langchain_mcp_adapters.tools.load_mcp_tools 的项目级封装，
加入工具白名单/黑名单过滤、前缀管理、错误处理。
"""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool

from common.utils.logger import get_logger

logger = get_logger(__name__)


async def load_tools(
    session,
    *,
    server_name: str = "",
    tool_name_prefix: bool = True,
    whitelist: list[str] | None = None,
    blacklist: list[str] | None = None,
    handle_errors: bool = True,
) -> list[BaseTool]:
    """从 MCP 会话加载工具，转为 LangChain BaseTool 列表。

    Args:
        session: MCP ClientSession（通过 SessionManager.connect() 获取）
        server_name: 服务器名称（用于日志 + 前缀）
        tool_name_prefix: 是否给工具名加 server_name 前缀
        whitelist: 仅加载这些工具（None=全部）
        blacklist: 排除这些工具（None=不排除）
        handle_errors: 工具执行异常时是否返回错误文本而非中断

    Returns:
        LangChain BaseTool 列表，可直接传给 create_react_agent(tools=...)
    """
    from langchain_mcp_adapters.tools import load_mcp_tools

    try:
        raw_tools = await load_mcp_tools(
            session,
            server_name=server_name or None,
        )
    except Exception as e:
        logger.error("Failed to load MCP tools from '%s': %s", server_name, e)
        return []

    # ── 过滤 ──
    filtered: list[BaseTool] = []
    for tool in raw_tools:
        # langchain-mcp-adapters 0.1.x 只接受 ``server_name``，不会自行
        # 改写 LangChain 工具名。调用协程在闭包中保留原始 MCP 名称，因此这里
        # 改名不会影响协议调用，但可隔离不同服务与原生 Agent 的同名工具。
        if tool_name_prefix and server_name:
            tool.name = f"{server_name}__{tool.name}"
        tool.handle_tool_error = handle_errors
        # 空列表也是明确授权结果：目录已发现但没有工具被授权时，不能回退为全量加载。
        if whitelist is not None and not _matches_tool_name(tool.name, whitelist, server_name):
            logger.debug("MCP tool '%s' skipped (not in whitelist)", tool.name)
            continue
        if blacklist and _matches_tool_name(tool.name, blacklist, server_name):
            logger.debug("MCP tool '%s' skipped (in blacklist)", tool.name)
            continue
        filtered.append(tool)

    logger.info(
        "MCP '%s': loaded %d tools%s",
        server_name or "default",
        len(filtered),
        f" (filtered from {len(raw_tools)})" if len(filtered) != len(raw_tools) else "",
    )
    return filtered


def _matches_tool_name(tool_name: str, names: list[str], server_name: str) -> bool:
    """同时兼容 MCP 原始工具名与适配器加上的服务前缀。"""
    if tool_name in names:
        return True
    if not server_name:
        return False
    return any(
        tool_name == f"{server_name}_{name}" or tool_name == f"{server_name}__{name}"
        for name in names
    )


async def load_all_tools(
    sessions: dict[str, Any],
    *,
    tool_name_prefix: bool = True,
    handle_errors: bool = True,
) -> list[BaseTool]:
    """从多个 MCP 会话批量加载工具。

    Args:
        sessions: {server_name: ClientSession} 字典
        tool_name_prefix: 是否给工具名加 server_name 前缀
        handle_errors: 工具执行异常时是否返回错误文本

    Returns:
        所有服务器的工具合并列表
    """
    all_tools: list[BaseTool] = []
    for name, session in sessions.items():
        tools = await load_tools(
            session,
            server_name=name,
            tool_name_prefix=tool_name_prefix,
            handle_errors=handle_errors,
        )
        all_tools.extend(tools)
    logger.info("Loaded %d total MCP tools from %d servers", len(all_tools), len(sessions))
    return all_tools
