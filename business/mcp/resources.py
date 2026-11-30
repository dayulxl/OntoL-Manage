"""MCP 资源适配 — MCP resource → LangChain 可消费格式。"""

from __future__ import annotations

from common.utils.logger import get_logger

logger = get_logger(__name__)


async def load_resources(session, *, server_name: str = "") -> list[dict]:
    """从 MCP 会话加载资源列表。

    Args:
        session: MCP ClientSession
        server_name: 服务器名称（用于日志）

    Returns:
        [{"uri": "...", "name": "...", "description": "...", "mimeType": "..."}, ...]
    """
    try:
        result = await session.list_resources()
        resources = []
        if hasattr(result, "resources"):
            for r in result.resources:
                resources.append({
                    "uri": getattr(r, "uri", ""),
                    "name": getattr(r, "name", ""),
                    "description": getattr(r, "description", ""),
                    "mime_type": getattr(r, "mimeType", ""),
                })
        logger.info("MCP '%s': loaded %d resources", server_name or "default", len(resources))
        return resources
    except Exception as e:
        logger.error("MCP '%s' load_resources failed: %s", server_name, e)
        return []


async def read_resource(session, uri: str) -> dict | None:
    """读取单个 MCP 资源内容。

    Args:
        session: MCP ClientSession
        uri: 资源 URI

    Returns:
        {"uri": ..., "mimeType": ..., "text": ...} or None
    """
    try:
        result = await session.read_resource(uri)
        contents = getattr(result, "contents", [])
        if not contents:
            return None
        first = contents[0]
        return {
            "uri": uri,
            "mime_type": getattr(first, "mimeType", ""),
            "text": getattr(first, "text", ""),
        }
    except Exception as e:
        logger.error("MCP read_resource '%s' failed: %s", uri, e)
        return None
