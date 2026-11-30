"""MCP 提示词适配 — MCP prompt → 可注入 Agent 的提示词片段。"""

from __future__ import annotations

from common.utils.logger import get_logger

logger = get_logger(__name__)


async def load_prompts(session, *, server_name: str = "") -> list[dict]:
    """从 MCP 会话加载提示词模板列表。

    Args:
        session: MCP ClientSession
        server_name: 服务器名称（用于日志）

    Returns:
        [{"name": "...", "description": "...", "arguments": [...]}, ...]
    """
    try:
        result = await session.list_prompts()
        prompts = []
        if hasattr(result, "prompts"):
            for p in result.prompts:
                prompts.append({
                    "name": getattr(p, "name", ""),
                    "description": getattr(p, "description", ""),
                    "arguments": [
                        {"name": a.name, "description": a.description, "required": a.required}
                        for a in (getattr(p, "arguments", None) or [])
                    ],
                })
        logger.info("MCP '%s': loaded %d prompts", server_name or "default", len(prompts))
        return prompts
    except Exception as e:
        logger.error("MCP '%s' load_prompts failed: %s", server_name, e)
        return []


async def get_prompt(session, name: str, arguments: dict | None = None) -> str | None:
    """获取并渲染单个 MCP 提示词。

    Args:
        session: MCP ClientSession
        name: 提示词名称
        arguments: 提示词参数

    Returns:
        渲染后的提示词文本，或 None
    """
    try:
        result = await session.get_prompt(name, arguments=arguments or {})
        messages = getattr(result, "messages", [])
        # 拼接所有消息内容
        parts = []
        for msg in messages:
            content = getattr(msg, "content", None)
            if hasattr(content, "text"):
                parts.append(content.text)
            elif isinstance(content, str):
                parts.append(content)
        return "\n".join(parts) if parts else None
    except Exception as e:
        logger.error("MCP get_prompt '%s' failed: %s", name, e)
        return None
