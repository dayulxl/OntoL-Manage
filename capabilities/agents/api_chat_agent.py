"""
Chat Agent — 推理管道
=====================
基于 LangGraph ReAct Agent 的多步推理管道：

1. 意图解析 — 拆解用户目标
2. 知识检索 — 图数据库（Memgraph/Neo4j） + SQLite 本体模型 + 推理机
3. 图遍历 — 最多 4 层关系检索
4. 步骤生成 — 动态拆分执行步骤 + 验收标准
5. 自校验 — 最多 3 次重试
6. 方案输出 — 最终计划
"""
import json
from typing import Optional, AsyncIterator

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent

from common.utils.logger import get_logger
from capabilities.prompts.api_chat_default_prompt import CHAT_DEFAULT_PROMPT

# ── 模块顶层导入：避免 LangGraph 异步执行时 lazy import 触发 _ModuleLock 死锁 ──
from business.chat.chat_service import (
    get_current_chat_id, get_current_cope_version, set_current_cope_version,
    get_chat,
)
from business.sandbox_wargame import ensure_cope_for_reasoning
from business.reasoning.forward_reason.graph_ops import get_driver as _get_neo4j_driver, run_cypher, search_nodes, traverse_neighbors

# ContextVar 跨 LangChain 工具调用不可靠，用模块变量兜底
_agent_chat_id: str = ""
_agent_copy_version: str = ""

logger = get_logger(__name__)

# =============================================================================
# System Prompt — 统一入口: business/prompts/common/llm-graph/chat_default_prompt.py
# =============================================================================

SYSTEM_PROMPT = CHAT_DEFAULT_PROMPT  # 保持兼容旧引用，等同于: CHAT_DEFAULT_PROMPT

# =============================================================================
# Agent Tools
# =============================================================================

@tool
async def search_knowledge_graph(keyword: str) -> str:
    """
    在图数据库（Memgraph）中搜索实体。返回匹配的节点及其属性。

    🔑 副本优先规则：如果当前对话绑定了副本场景，优先搜索副本空间（copy_version），
    副本中没找到或副本无数据时，自动回退搜索原始数据（无 copy_version）。

    Args:
        keyword: 搜索关键词（实体名称、编码等）
    """
    try:
        from infrastructure.db.ontol_db import queryByName

        result = await queryByName(keyword, limit=30)
        nodes = result.get("nodes", [])
        if not nodes:
            return f"未找到与 '{keyword}' 相关的实体。"
        return json.dumps(result, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"ok": False, "error": str(e), "fallback": "请检查图数据库连接状态或使用 search_ontology_models 替代"}, ensure_ascii=False)


@tool
async def fuzzy_search_graph(keyword: str) -> str:
    """在图数据库中按关键词模糊搜索，匹配节点 name / synonym / query_variant 三个属性，
    返回匹配节点及其之间的关联边。

    相比 search_knowledge_graph（只返回节点），本工具额外返回边数据。

    Args:
        keyword: 搜索关键词（实体名称、同义词、变体词）
    """
    try:
        from infrastructure.db.ontol_db import queryByName

        result = await queryByName(keyword, limit=30)
        return json.dumps(result, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


@tool
async def expand_downstream(node_id: int) -> str:
    """从指定节点向下游展开 20 层，返回 {nodes, edges} 可直接喂给 call_reasoner。

    每次调用展开 20 层。不够深 → 拿末端的 snowflake_id 再调一次，继续往下扩。
    只查原始图（copy_version IS NULL），不碰副本数据。
    多次调用的结果手动合并 nodes + edges 后传给 call_reasoner。

    Args:
        node_id: 起始节点 snowflake_id
    """
    from infrastructure.graph.neo4j import get_driver as _gd
    driver = await _gd()

    nodeMap = {}
    edgeMap = {}
    visited = set()
    max_depth = 20
    queue = [(int(node_id), 0)]

    async with driver.session() as session:
        while queue and len(nodeMap) < 1000:
            sf, depth = queue.pop(0)
            if sf in visited: continue
            visited.add(sf)

            # 取节点自身
            if sf not in nodeMap:
                nr = await session.run(
                    "MATCH (n {snowflake_id: $sf}) WHERE n.copy_version IS NULL OR n.copy_version = '' RETURN n",
                    sf=sf)
                rec = await nr.single()
                if rec:
                    n = rec["n"]
                    nodeMap[sf] = {"snowflake_id": n.get("snowflake_id"), "labels": list(n.labels), "properties": dict(n.items())}

            if depth >= max_depth: continue

            # 取出边 — n、m、e 全部过滤原图
            er = await session.run(
                "MATCH (n {snowflake_id: $sf})-[e]->(m) "
                "WHERE (n.copy_version IS NULL OR n.copy_version = '') "
                "  AND (m.copy_version IS NULL OR m.copy_version = '') "
                "  AND (e.copy_version IS NULL OR e.copy_version = '') "
                "RETURN e, m",
                sf=sf)
            async for rec in er:
                e = rec["e"]; m = rec["m"]
                msf = m.get("snowflake_id"); esf = e.get("snowflake_id")
                if msf is None or esf is None: continue
                if msf not in nodeMap:
                    nodeMap[msf] = {"snowflake_id": msf, "labels": list(m.labels), "properties": dict(m.items())}
                if esf not in edgeMap:
                    edgeMap[esf] = {"snowflake_id": esf, "type": e.type,
                                    "source_snowflake_id": sf, "target_snowflake_id": msf,
                                    "properties": dict(e.items())}
                if msf not in visited:
                    queue.append((msf, depth + 1))

    nodes_list = list(nodeMap.values())
    edges_list = list(edgeMap.values())
    return json.dumps({
        "nodes": nodes_list,
        "edges": edges_list,
        "node_count": len(nodes_list),
        "edge_count": len(edges_list),
    }, ensure_ascii=False, indent=2)


@tool
async def call_reasoner(
    nodes_json: str = "",
    edges_json: str = "",
    confidence_threshold: float = 0.5,
    # filterPath 固定条件
    node_name: str = "",
    node_props_json: str = "",
    edge_type: str = "",
    edge_props_json: str = "",
    # filterPath 结构化条件
    node_conditions_json: str = "",
    edge_conditions_json: str = "",
    # filterPath 路径优选
    pick_mode: str = "",
    # 初始节点属性覆盖（JSON 属性名→属性值，无值不赋）
    init_node_props_json: str = "",
) -> str:
    """对传入的节点+边列表执行 过滤 → 推理（filter_engine）。

    Args:
        nodes_json: 节点 JSON 数组 [{\"snowflake_id\": 123}, ...]
        edges_json: 边 JSON 数组 [{\"snowflake_id\": 456, \"type\": \"R_TRIGGERS\",
                      \"source_snowflake_id\": 111, \"target_snowflake_id\": 222}, ...]
        copy_version: 副本版本号，留空自动创建
        confidence_threshold: 置信度阈值 0~1（默认 0.5）

    过滤 — 不要就不传:
        node_name: 节点 name 包含此子串
        node_props_json: {\"ont_type\": \"M_ENTITY\"}
        edge_type: \"R_TRIGGERS\" 只保留此类型边
        edge_props_json: {\"ontoL_condition\": \"true\"}
        node_conditions_json: [{\"field\":\"capacity\",\"op\":\"gt\",\"value\":\"100\"}]
        edge_conditions_json: 同上
          op: eq/ne/gt/gte/lt/lte/contains/in/exists/not_exists，多条件 AND

    路径优选 — 过滤后多条边选最优:
        pick_mode=\"03\" — 最小代价（默认按 ontoL_weight_value，可 \"03:my_prop\"）
        pick_mode=\"04\" — 最大价值（默认按 ontoL_weight_value，可 \"04:my_prop\"）
    """
    # 副本创建只在推理机：无则创建+绑定，有则复用刷新初始节点
    chat_id = get_current_chat_id() or _agent_chat_id
    if not chat_id:
        return json.dumps({"ok": False, "error": "未获取到对话ID"}, ensure_ascii=False)
    # 副本名称 = 对话名称 + " - AI推理"
    import asyncio as _asyncio
    cope_chat_name = "新对话"
    try:
        chat_info = await _asyncio.to_thread(get_chat, chat_id)
        cope_chat_name = (chat_info.get("name") or "新对话") if chat_info else "新对话"
    except Exception: pass
    first_node = {}
    try: first_node = (json.loads(nodes_json) or [{}])[0] if nodes_json else {}
    except: pass
    copy_version = ensure_cope_for_reasoning(
        chat_id, chat_name=cope_chat_name + " - AI推理",
        init_note_id=str(first_node.get("snowflake_id", "")),
        init_note_name=first_node.get("name", "") or "")
    if not copy_version:
        return json.dumps({"ok": False, "error": "创建副本失败"}, ensure_ascii=False)

    if not nodes_json and not edges_json:
        return json.dumps({"ok": False, "error": "nodes_json 和 edges_json 不能都为空"}, ensure_ascii=False)

    try: nodes = json.loads(nodes_json) if nodes_json else []
    except json.JSONDecodeError: return json.dumps({"ok": False, "error": "nodes_json 解析失败"}, ensure_ascii=False)
    try: edges = json.loads(edges_json) if edges_json else []
    except json.JSONDecodeError: return json.dumps({"ok": False, "error": "edges_json 解析失败"}, ensure_ascii=False)

    try: node_props = json.loads(node_props_json) if node_props_json else None
    except json.JSONDecodeError: return json.dumps({"ok": False, "error": "node_props_json 解析失败"}, ensure_ascii=False)
    try: edge_props = json.loads(edge_props_json) if edge_props_json else None
    except json.JSONDecodeError: return json.dumps({"ok": False, "error": "edge_props_json 解析失败"}, ensure_ascii=False)
    try: init_node_props = json.loads(init_node_props_json) if init_node_props_json else None
    except json.JSONDecodeError: return json.dumps({"ok": False, "error": "init_node_props_json 解析失败"}, ensure_ascii=False)

    # 结构化条件 → Lambda
    def _build(specs_json):
        if not specs_json: return None
        try: specs = json.loads(specs_json)
        except json.JSONDecodeError: raise ValueError("conditions JSON 解析失败")
        if not specs: return None
        fns = []
        for s in specs:
            f, o, v = s.get("field",""), s.get("op","eq"), str(s.get("value",""))
            if o == "ne": fns.append(lambda p, ff=f, vv=v: str(p.get(ff,"")) != vv)
            elif o == "gt": fns.append(lambda p, ff=f, vv=v: float(p.get(ff,0) or 0) > float(vv))
            elif o == "gte": fns.append(lambda p, ff=f, vv=v: float(p.get(ff,0) or 0) >= float(vv))
            elif o == "lt": fns.append(lambda p, ff=f, vv=v: float(p.get(ff,0) or 0) < float(vv))
            elif o == "lte": fns.append(lambda p, ff=f, vv=v: float(p.get(ff,0) or 0) <= float(vv))
            elif o == "contains": fns.append(lambda p, ff=f, vv=v: vv in str(p.get(ff,"")))
            elif o == "in": vs = [x.strip() for x in v.split(",")]; fns.append(lambda p, ff=f, vs=vs: str(p.get(ff,"")) in vs)
            elif o == "exists": fns.append(lambda p, ff=f: p.get(ff) is not None)
            elif o == "not_exists": fns.append(lambda p, ff=f: p.get(ff) is None)
            else: fns.append(lambda p, ff=f, vv=v: str(p.get(ff,"")) == vv)
        return fns
    try: nf = _build(node_conditions_json)
    except Exception as e: return json.dumps({"ok": False, "error": f"node_conditions: {e}"}, ensure_ascii=False)
    try: ef = _build(edge_conditions_json)
    except Exception as e: return json.dumps({"ok": False, "error": f"edge_conditions: {e}"}, ensure_ascii=False)

    from business.reasoning.forward_reason.forward_target_chain_reason.engine_api_chat import filter_engine

    result = {"log": [], "nodes": [], "edge_cards": [], "error": None}
    try:
        async for event in filter_engine(
            pathResult={"nodes": nodes, "edges": edges},
            nodeName=node_name, nodeProps=node_props,
            edgeType=edge_type, edgeProps=edge_props,
            nodeFns=nf, edgeFns=ef,
            pickMode=pick_mode,
            confidence_threshold=confidence_threshold,
            copy_version=copy_version,
            init_node_props=init_node_props,
        ):
            result["log"].append(event.message)
            if event.event == "edge_card": result["edge_cards"].append(event.data)
            elif event.event == "node_done": result["nodes"].append(event.data)
            elif event.event == "error": result["error"] = event.message
    except Exception as e:
        result["error"] = str(e)
        import traceback
        result["traceback"] = traceback.format_exc()

    result["ok"] = result["error"] is None
    return json.dumps(result, ensure_ascii=False, indent=2)


# ═══════════════════════════════════════════════════════════════════
# 路径过滤工具
# ═══════════════════════════════════════════════════════════════════


# =============================================================================
# Agent 创建
# =============================================================================

AGENT_TOOLS = [
    search_knowledge_graph,
    fuzzy_search_graph,
    expand_downstream,
    call_reasoner,
]


def _build_dynamic_prompt(scene_prompts: list[dict]) -> str:
    """构建动态系统提示词：基础 SYSTEM_PROMPT + 场景提示词目录。

    Agent 会根据用户意图自动匹配 prompt_description，选择最合适的模板。
    """
    if not scene_prompts:
        return SYSTEM_PROMPT

    catalog_parts = []
    for i, p in enumerate(scene_prompts, 1):
        desc = p.get("prompt_description") or p.get("prompt_desc") or ""
        content = p.get("prompt_content") or ""
        if not content:
            continue
        catalog_parts.append(
            f"### 模板{i}: {p.get('name', '未命名')}\n"
            f"**调用时机**: {desc}\n"
            f"**内容**:\n{content}"
        )

    if not catalog_parts:
        return SYSTEM_PROMPT

    catalog = "\n\n".join(catalog_parts)
    return SYSTEM_PROMPT + f"""

---
## 可用场景提示词模板

当前对话绑定了一个或多个场景，每个场景提供了针对性的提示词模板。你需要根据用户的问题和意图，动态选择最合适的模板来执行任务。

{catalog}

---
**路由规则（必须遵守）**:
1. 分析用户最新的问题，判断它是否匹配某个模板的"调用时机"描述
2. 如果匹配，严格遵循该模板的"内容"来执行任务（模板内容优先级高于默认管道流程）
3. 如果不匹配任何模板，或者模板内容与当前任务无关，使用默认的管道流程（6步推理）
4. 在一次对话中，随着用户意图变化，可以动态切换不同的模板
5. 每次回复时，简单说明你正在使用哪个模板（或使用默认流程）
"""


async def create_chat_agent(
    model_name: str = "",
    scene_prompts: list[dict] | None = None,
    mcp_tools: list | None = None,
):
    """创建配置好工具和系统提示的 ReAct Agent。

    Args:
        model_name: LLM 模型 config_id (ontol_llm_config.id)。
        scene_prompts: 场景提示词列表 [{name, prompt_description, prompt_content}]。
                       如果提供，Agent 会根据用户意图动态匹配。
    """
    from business.llm_manage.llm_service import get_llm

    if not model_name:
        raise ValueError("未指定模型名称")

    llm = get_llm(model_name)

    prompt = _build_dynamic_prompt(scene_prompts or [])
    agent = create_react_agent(model=llm, tools=[*AGENT_TOOLS, *(mcp_tools or [])], prompt=prompt)
    return agent


async def run_chat_agent(
    messages: list[dict],
    model_name: str = "",
    scene_prompts: list[dict] | None = None,
    chat_id: str = "",
    cope_version_id: str = "",
    use_mcp: bool = False,
) -> AsyncIterator[dict]:
    """
    运行 Chat Agent 管道，流式返回结果。

    Args:
        messages: 对话消息列表。
        model_name: LLM 模型 config_id。
        scene_prompts: 场景提示词列表，由 Agent 动态匹配。
        chat_id: 对话 ID（call_reasoner 需要用来创建副本）。
        cope_version_id: 副本 ID，传空则 call_reasoner 自动创建。

    Yields:
        {"type": "content", "content": "..."}
        {"type": "tool_call", "tool": "...", "args": {...}}
        {"type": "tool_result", "tool": "...", "result": "..."}
        {"type": "error", "error": "..."}
        {"type": "done"}
    """
    # 跨 LangChain 工具调用的可靠通道（模块变量，call_reasoner 中读取）
    global _agent_chat_id, _agent_copy_version
    _agent_chat_id = chat_id
    _agent_copy_version = cope_version_id
    from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

    # 转换消息格式
    lc_messages = []
    for m in messages:
        role = m.get("role", "user")
        content = m.get("content", "")
        if role == "user":
            lc_messages.append(HumanMessage(content=content))
        elif role == "assistant":
            lc_messages.append(AIMessage(content=content))
        elif role == "system":
            lc_messages.append(SystemMessage(content=content))

    mcp_client = None
    try:
        mcp_tools = []
        if use_mcp:
            from business.mcp.client import create_agent_tool_client
            mcp_client, mcp_tools = await create_agent_tool_client(AGENT_TOOLS)
        agent = await create_chat_agent(model_name, scene_prompts=scene_prompts, mcp_tools=mcp_tools)
        # 使用 astream_events 获取详细的流式事件
        async for event in agent.astream_events(
            {"messages": lc_messages},
            version="v2",
            config={"recursion_limit": 100},
        ):
            kind = event.get("event", "")

            if kind == "on_chat_model_stream":
                chunk = event.get("data", {}).get("chunk", None)
                if chunk and hasattr(chunk, "content") and chunk.content:
                    yield {"type": "content", "content": chunk.content}

            elif kind == "on_tool_start":
                tool_name = event.get("name", "unknown")
                tool_input = event.get("data", {}).get("input", {})
                yield {"type": "tool_call", "tool": tool_name, "args": tool_input}

            elif kind == "on_tool_end":
                tool_name = event.get("name", "unknown")
                output = event.get("data", {}).get("output", "")
                # Extract actual content from ToolMessage
                if hasattr(output, "content"):
                    raw = output.content
                    if isinstance(raw, list):
                        result_str = "".join(item.get("text", "") for item in raw)
                    else:
                        result_str = str(raw)
                    logger.info("[run_chat_agent] tool_result ToolMessage", extra={"tool": tool_name, "raw_type": type(raw).__name__, "len": len(result_str) if result_str else 0})
                elif isinstance(output, str):
                    result_str = output
                    logger.info("[run_chat_agent] tool_result str", extra={"tool": tool_name, "len": len(result_str)})
                else:
                    result_str = str(output) if output else ""
                    logger.info("[run_chat_agent] tool_result other", extra={"tool": tool_name, "type": type(output).__name__})
                yield {"type": "tool_result", "tool": tool_name, "result": result_str}

            elif kind == "on_tool_error":
                tool_name = event.get("name", "unknown")
                error_str = str(event.get("data", {}).get("error", ""))[:1000]
                logger.error("[run_chat_agent] on_tool_error", extra={"tool": tool_name, "error": error_str})
                import json as _json
                yield {"type": "tool_result", "tool": tool_name,
                       "result": _json.dumps({"ok": False, "error": error_str}, ensure_ascii=False)}

            elif kind not in ("on_chat_model_start", "on_chat_model_end",
                              "on_chain_start", "on_chain_end",
                              "on_retriever_start", "on_retriever_end"):
                # [FEAT] 未知事件类型——记录日志用于调试
                logger.info("[run_chat_agent] unhandled event", extra={
                    "kind": kind, "name": event.get("name", ""),
                    "data_keys": list(event.get("data", {}).keys()) if isinstance(event.get("data"), dict) else "?"
                })

    except Exception as e:
        logger.error("[run_chat_agent] exception", extra={"error": str(e)[:500]})
        yield {"type": "error", "error": str(e)}
    finally:
        if mcp_client is not None:
            await mcp_client.disconnect()

    yield {"type": "done"}
