"""MCP (Model Context Protocol) 业务模块 — langchain-mcp-adapters 模式。

封装 langchain_mcp_adapters，提供项目级的:
- 多服务器配置加载（JSON / 环境变量 / DB）
- 会话生命周期管理（自动重试 + 结构化日志）
- MCP tool → LangChain BaseTool 转换（白名单/黑名单过滤）
- MCP resource / prompt 加载

目录结构:
    config.py      — 服务器配置定义 + 加载器 (MCPServerConfig / SSEConnection / StdioConnection)
    session.py     — 会话管理 (SessionManager / sse_session / stdio_session)
    client.py      — 多服务器客户端 (MCPClient: 统一连接 → 加载 tools/resources/prompts)
    tools.py       — 工具适配 (load_tools: session → LangChain BaseTool[])
    resources.py   — 资源适配 (load_resources / read_resource)
    prompts.py     — 提示词适配 (load_prompts / get_prompt)

使用方式:
    # 1. 从配置文件加载
    from business.mcp import create_client
    client = await create_client("config/mcp_servers.json")

    # 2. 获取 LangChain 工具 → 传给 Agent
    tools = client.get_tools()
    agent = create_react_agent(model=llm, tools=tools, prompt=...)

    # 3. 获取 MCP 提示词模板
    prompts = client.get_prompts()

    # 4. 单服务器快速连接
    from business.mcp import sse_session, load_tools
    async with sse_session("http://localhost:3001/sse") as session:
        tools = await load_tools(session)
"""

from business.mcp.client import MCPClient, create_client
from business.mcp.config import (
    MCPServerConfig,
    SSEConnection,
    StdioConnection,
    StreamableHttpConnection,
    load_mcp_config,
    load_mcp_config_from_env,
)
from business.mcp.management_service import load_enabled_server_configs, load_managed_server_configs
from business.mcp.prompts import get_prompt, load_prompts
from business.mcp.resources import load_resources, read_resource
from business.mcp.session import SessionManager, sse_session, stdio_session
from business.mcp.tools import load_all_tools, load_tools

__all__ = [
    # Client
    "create_client",
    "MCPClient",
    # Config
    "MCPServerConfig",
    "SSEConnection",
    "StdioConnection",
    "StreamableHttpConnection",
    "load_mcp_config",
    "load_mcp_config_from_env",
    "load_enabled_server_configs",
    "load_managed_server_configs",
    # Session
    "SessionManager",
    "sse_session",
    "stdio_session",
    # Tools
    "load_tools",
    "load_all_tools",
    # Resources
    "load_resources",
    "read_resource",
    # Prompts
    "load_prompts",
    "get_prompt",
]
