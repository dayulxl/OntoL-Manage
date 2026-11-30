"""用于 MCP 客户端集成校验的最小 Stdio 服务。"""

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("integration-test")


@mcp.tool()
def echo_mcp(value: str) -> str:
    """返回输入值，验证 MCP 工具调用链。"""
    return f"echo:{value}"


if __name__ == "__main__":
    mcp.run(transport="stdio")
