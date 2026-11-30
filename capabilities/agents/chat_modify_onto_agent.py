"""chat_modify_onto_agent — /ontology 页面专用。直接改原始图，不走副本，不调推理机。"""

import json
from contextvars import ContextVar
from typing import AsyncIterator

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent

from common.utils.logger import get_logger
from business.reasoning.forward_reason.graph_ops import run_cypher, search_nodes

logger = get_logger(__name__)

from capabilities.prompts.chat_modify_onto_default_prompt import CHAT_MODIFY_ONTO_DEFAULT_PROMPT

SYSTEM_PROMPT = CHAT_MODIFY_ONTO_DEFAULT_PROMPT

# 当前操作用户，用 ContextVar 隔离并发请求
_current_user_id: ContextVar[str] = ContextVar("chat_modify_user_id", default="")


def set_current_user(user_id: str) -> None:
    """设置当前操作用户 ID（路由层在每次请求时调用）。"""
    _current_user_id.set(user_id)


@tool
async def search_knowledge_graph(keyword: str) -> str:
    """在图数据库搜索实体。返回匹配节点及属性。"""
    try:
        from infrastructure.db.ontol_db import queryByName
        return json.dumps(await queryByName(keyword, limit=30), ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


@tool
async def execute_cypher(query: str) -> str:
    """执行 Cypher。读和写都支持。

    约束: snowflake_id 用 $sf int 参数, 字符串用单引号, 查原图过滤 copy_version, 双 MATCH 用 WITH 分隔
    """
    if not query.strip(): return json.dumps({"ok": False, "error": "Cypher 为空"})
    try:
        return json.dumps(await run_cypher(query), ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


@tool
def get_ontology_knowledge(topic: str) -> str:
    """加载本体知识。topic: dsl / generation / cascade / edge_validation / prefixes"""
    from business.prompts import (
        ONTOLOGY_CASCADE_SPEC, ONTOLOGY_PREFIXES, ONTOLOGY_EDGE_VALIDATION,
        ONTOLOGY_GENERATION_FULL, ONTOLOGY_DSL_SPEC,
    )
    specs = {"dsl": ONTOLOGY_DSL_SPEC, "generation": ONTOLOGY_GENERATION_FULL,
             "edge_validation": ONTOLOGY_EDGE_VALIDATION, "cascade": ONTOLOGY_CASCADE_SPEC,
             "prefixes": ONTOLOGY_PREFIXES}
    return specs.get(topic, f"未知 topic: {topic}。可选: {', '.join(specs.keys())}")


@tool
async def log_model_change(
    name: str,
    change_type: str = "01",
    description: str = "",
    details: list[dict] | None = None,
) -> str:
    """写入模型修改日志——每次成功修改图数据后必须调用。

    参数:
        name:         变更批次名称，如 "AI修改-2026-07-31"
        change_type:  变更类型: "00"=新增 "01"=修改 "02"=删除
        description:  变更说明（自然语言描述本次修改了什么）
        details:      明细列表 [{field_name, field_label, old_value, new_value, change_kind}, ...]
                      change_kind 取值: "added" / "modified" / "removed"

    注意: model_id / model_name / create_user 由系统自动注入，不需要传。
    """
    from business.updateLog import insert_model_change
    # 从 ContextVar 获取当前操作用户，并发安全
    create_user = _current_user_id.get()
    try:
        # model_id 和 model_name 由调用方不传时自动取空（日志不强制绑模型）
        log_id = await insert_model_change(
            name=name,
            model_id="",
            model_name="",
            change_type=change_type,
            description=description,
            details=details or [],
            create_user=create_user,
        )
        return json.dumps({"ok": True, "log_id": log_id, "message": f"修改日志已记录，ID={log_id}"}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


AGENT_TOOLS = [search_knowledge_graph, execute_cypher, get_ontology_knowledge, log_model_change]


async def create_chat_agent(model_name: str = "", mcp_tools: list | None = None):
    if not model_name: raise ValueError("未指定模型名称")
    from business.llm_manage.llm_service import get_llm
    return create_react_agent(model=get_llm(model_name), tools=[*AGENT_TOOLS, *(mcp_tools or [])], prompt=SYSTEM_PROMPT)


async def run_chat_agent(messages: list[dict], model_name: str = "", scene_prompts: list[dict] | None = None, user_id: str = "", use_mcp: bool = False) -> AsyncIterator[dict]:
    # 注入当前用户
    if user_id:
        set_current_user(user_id)
    lc_messages = []
    for m in messages:
        role, content = m.get("role", "user"), m.get("content", "")
        if role == "user": lc_messages.append(HumanMessage(content=content))
        elif role == "assistant": lc_messages.append(AIMessage(content=content))
        elif role == "system": lc_messages.append(SystemMessage(content=content))

    mcp_client = None
    try:
        mcp_tools = []
        if use_mcp:
            from business.mcp.client import create_agent_tool_client
            mcp_client, mcp_tools = await create_agent_tool_client(AGENT_TOOLS)
        agent = await create_chat_agent(model_name, mcp_tools=mcp_tools)
        async for event in agent.astream_events({"messages": lc_messages}, version="v2", config={"recursion_limit": 100}):
            kind = event.get("event", "")
            if kind == "on_chat_model_stream":
                chunk = event.get("data", {}).get("chunk")
                if chunk and hasattr(chunk, "content") and chunk.content:
                    yield {"type": "content", "content": chunk.content}
            elif kind == "on_tool_start":
                yield {"type": "tool_call", "tool": event.get("name", "unknown"), "args": event.get("data", {}).get("input", {})}
            elif kind == "on_tool_end":
                output = event.get("data", {}).get("output", "")
                if hasattr(output, "content"):
                    raw = output.content
                    if isinstance(raw, str):
                        result_str = raw
                    else:
                        result_str = "".join(item.get("text", "") if isinstance(item, dict) else str(item) for item in raw)
                elif isinstance(output, str): result_str = output
                else: result_str = str(output) if output else ""
                yield {"type": "tool_result", "tool": event.get("name", "unknown"), "result": result_str}
            elif kind == "on_tool_error":
                err = str(event.get("data", {}).get("error", ""))[:1000]
                yield {"type": "tool_result", "tool": event.get("name", "unknown"), "result": json.dumps({"ok": False, "error": err})}
    except Exception as e:
        logger.error("[modify_agent] exception", extra={"error": str(e)[:500]})
        yield {"type": "error", "error": str(e)}
    finally:
        if mcp_client is not None:
            await mcp_client.disconnect()
    yield {"type": "done"}
