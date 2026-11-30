"""
对话 API 路由
-----------
基于 LangGraph ReAct Agent 的多步推理管道：
意图解析 → 知识检索 → 推理校验 → 图遍历 → 步骤生成 → 自校验 → 方案输出
模型来源：DB 配置 (ontol_llm_config) → business/llm_manage/llm_service.get_llm()
"""
import asyncio
import json
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Optional


class ChatRequest(BaseModel):
    messages: list[dict] = Field(..., description='对话历史 [{"role":"user","content":"..."}, ...]')
    model: str = Field("", description="模型 config_id (ontol_llm_config.id)")
    temperature: float = Field(0, description="生成温度")
    max_tokens: int = Field(4096, description="最大输出 token 数")
    scene_ids: list[str] = Field(default_factory=list, description="对话绑定的场景 ID 列表")
    chat_id: str = Field("", description="对话 ID (ontol_char.id)")
    login_user: str | None = Field(default=None, max_length=128, description="外部调用方的登录人显示名称，可为空")
    org_department: str | None = Field(default=None, max_length=128, description="外部调用方的组织部门显示名称，可为空")
    cope_version_id: str = Field("", description="推演副本 ID，空则自动创建")
    tool_mode: str = Field("agent", description="工具模式: 'agent'=ReAct Agent(全工具) / 'chat_only'=纯LLM(零工具,仅对话)")


router = APIRouter(tags=["Chat"])


from business.llm_manage.llm_service import get_llm
from business.scene_chat_test.page_scaffold import has_scene_test_page
from infrastructure.db.scene_repo import scene_exists


@router.post("/public/scene-chat/chat")
async def public_scene_chat(request: ChatRequest, req: Request):
    """Chat only within one existing standalone scene page."""
    if len(request.scene_ids) != 1 or request.tool_mode != "agent":
        raise HTTPException(status_code=400, detail="仅支持单场景对话")
    scene_id = request.scene_ids[0]
    if not has_scene_test_page(scene_id) or not await asyncio.to_thread(scene_exists, scene_id):
        raise HTTPException(status_code=404, detail="场景不存在或已删除")
    if request.cope_version_id:
        raise HTTPException(status_code=400, detail="不支持指定推演副本")
    return await chat(request, req)


async def _runtime_actor(request: ChatRequest, req: Request) -> tuple[str | None, str | None]:
    from gateway.middleware.auth import get_runtime_log_actor

    if req.url.path == "/api/v1/public/scene-chat/chat":
        login_user = request.login_user.strip() or None if request.login_user else None
        org_department = request.org_department.strip() or None if request.org_department else None
        if login_user or org_department:
            return login_user, org_department
    return await get_runtime_log_actor(req)


async def _mcp_execution_authorized(request: Request) -> bool:
    """MCP 是额外能力：无执行权限时仍保持原生 Agent 可用。"""
    from business.mcp import management_service
    from business.security.auth_service import load_permissions, verify_token
    from infrastructure.db.user_repo import find_user_by_id

    if not await asyncio.to_thread(management_service.has_runnable_server):
        return False
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        return False
    payload = verify_token(authorization[7:].strip())
    user_id = str((payload or {}).get("user_id") or "").strip()
    if not user_id:
        return False
    user = await asyncio.to_thread(find_user_by_id, user_id)
    if not user or str(user.get("status", "0")) != "1":
        return False
    permissions = await load_permissions(user_id)
    return "*" in permissions or "mcp:execute" in permissions


async def _load_scene_prompts(scene_ids: list[str]) -> list[dict]:
    """加载场景下的所有提示词，返回 [{name, prompt_description, prompt_content}]。"""
    if not scene_ids:
        return []

    import asyncio
    from infrastructure.db.db_driver import get_driver
    placeholders = ",".join("?" * len(scene_ids))
    return await asyncio.to_thread(
        get_driver().fetchall_sync,
        f"SELECT name, prompt_description, prompt_content "
        f"FROM ontol_scene_prompt "
        f"WHERE scene_id IN ({placeholders}) AND delete_flag='0' "
        f"ORDER BY create_time",
        tuple(scene_ids),
    )


@router.get("/pipeline-steps")
async def pipeline_steps():
    """
    获取管道步骤定义（SSOT）。

    前端在初始化时调用此端点获取步骤列表，避免硬编码。
    返回: {"steps": [{"key": "intent_parse", "label": "意图解析"}, ...]}
    """
    from capabilities.prompts.pipeline_steps import step_label_kv, TOOL_TO_STEP
    return {
        "steps": step_label_kv(),
        "tool_step_map": {k: v for k, v in TOOL_TO_STEP.items()},
    }


@router.get("/debug/reasoner-sig")
async def debug_reasoner_sig():
    """[DEBUG] 返回 run_reasoning 的实际签名和调用链。"""
    import inspect, sys
    from business.reasoning.forward_reason.forward_target_chain_reason import walk_edge_chain_by_mode as rr_fn
    from business.chat.chat_service import run_chat_reasoning as rcr_fn
    rr_sig = str(inspect.signature(rr_fn))
    rcr_sig = str(inspect.signature(rcr_fn))
    rr_src_lines, rr_src_start = inspect.getsourcelines(rr_fn)
    rcr_src_lines, rcr_src_start = inspect.getsourcelines(rcr_fn)
    # 找实际传参行
    rr_calls = [(rr_src_start + i, l.strip()) for i, l in enumerate(rr_src_lines) if "init_node" in l]
    rcr_calls = [(rcr_src_start + i, l.strip()) for i, l in enumerate(rcr_src_lines) if "init_node" in l]
    return {
        "run_reasoning_signature": rr_sig,
        "run_reasoning_call_lines": rr_calls,
        "run_chat_reasoning_signature": rcr_sig,
        "run_chat_reasoning_call_lines": rcr_calls,
        "sys_path": sys.path[:3],
    }


@router.post("/chat")
async def chat(request: ChatRequest, req: Request):
    """流式对话接口 —— 多步推理管道 (SSE)。

    提示词路由规则：
    - 未绑定场景 → 使用默认 SYSTEM_PROMPT
    - 绑定了场景 → 加载场景下所有提示词，由 Agent 动态匹配 prompt_description
    """

    # 解析并预检模型
    if not request.model:
        raise HTTPException(status_code=400, detail="未指定模型，请在下拉框中选择一个模型")
    try:
        llm = get_llm(request.model)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))

    # 加载场景提示词
    scene_prompts = await _load_scene_prompts(request.scene_ids)

    cope_version_id = request.cope_version_id.strip() if request.cope_version_id else ""

    async def event_generator():
        from business.runtime_log.runtime_log_service import finish_run, record_stream_event, start_run
        from urllib.parse import urlparse

        referer = req.headers.get("referer", "")
        page_path = urlparse(referer).path.rstrip("/") or "/api_chat"
        user_message = next(
            (str(item.get("content", "")) for item in reversed(request.messages) if item.get("role") == "user"), ""
        )
        runtime_run_id = ""
        runtime_started_at = 0.0
        runtime_scene_id = next((item.strip() for item in request.scene_ids if item and item.strip()), "")
        runtime_answer: list[str] = []
        runtime_error = ""
        runtime_sequence = 1
        try:
            try:
                login_user, org_department = await _runtime_actor(request, req)
                runtime_run_id, runtime_started_at = await start_run(
                    scene_ids=request.scene_ids, chat_id=request.chat_id, page_path=page_path,
                    model_id=request.model, user_message=user_message,
                    login_user=login_user, org_department=org_department,
                )
                runtime_sequence = 2
            except Exception:
                # 日志中心不可用时，对话仍需保持可用。
                runtime_run_id = ""

            if request.tool_mode == 'chat_only':
                from langchain_core.messages import HumanMessage, SystemMessage, AIMessage

                # 通用对话系统角色：专业的填表单顾问
                FORM_ADVISOR_SYSTEM_PROMPT = (
                    "你是一个专业的填表单顾问，你要帮助用户填写表单。"
                    "你需要理解用户提供的表单内容，逐项解释每个字段的含义和填写要求，"
                    "帮助用户正确、完整地填写每一栏。"
                    "如果用户提供了表单图片或文本，请仔细分析后给出逐项填写建议。"
                    "对于不确定的字段，要向用户询问澄清，不要随意猜测。"
                )

                # 将系统角色作为第一条消息注入
                lc_messages = [SystemMessage(content=FORM_ADVISOR_SYSTEM_PROMPT)]

                role_map = {'user': HumanMessage, 'assistant': AIMessage, 'system': SystemMessage}
                for m in request.messages:
                    content = m.get('content', '')
                    if isinstance(content, str) and content.strip():
                        cls = role_map.get(m.get('role', ''))
                        if cls:
                            lc_messages.append(cls(content=content))

                async for chunk in llm.astream(lc_messages):
                    content = chunk.content if hasattr(chunk, 'content') else str(chunk)
                    if content:
                        runtime_answer.append(str(content))
                        yield f"data: {json.dumps({'type': 'content', 'content': content}, ensure_ascii=False)}\n\n"
            else:
                # ── agent 模式: 按页面 URL 路由到不同 Agent ──
                from business.chat.chat_service import set_current_cope_version, set_current_chat_id, touch_chat
                from common.utils.logger import get_logger
                route_logger = get_logger("chat_route")

                set_current_cope_version(cope_version_id)
                set_current_chat_id(request.chat_id)
                touch_chat(request.chat_id)

                # 从鉴权中间件注入的请求上下文获取当前用户
                from gateway.middleware.auth import request_context as auth_ctx
                _ctx = auth_ctx.get()
                _username = _ctx.get("username", "") if _ctx else ""
                use_mcp = await _mcp_execution_authorized(req)

                if page_path == "/ontology":
                    from capabilities.agents.chat_modify_onto_agent import run_chat_agent
                    _events = run_chat_agent(request.messages, request.model, scene_prompts=scene_prompts,
                                             user_id=_username, use_mcp=use_mcp)
                elif "/sandbox-wargame-copy-forward-chain" in referer:
                    from capabilities.agents.sandbox_chat_agent import run_chat_agent
                    _events = run_chat_agent(request.messages, request.model, scene_prompts=scene_prompts, use_mcp=use_mcp)
                else:
                    from capabilities.agents.api_chat_agent import run_chat_agent
                    _events = run_chat_agent(request.messages, request.model, scene_prompts=scene_prompts,
                                              chat_id=request.chat_id, cope_version_id=cope_version_id, use_mcp=use_mcp)

                async for event in _events:
                    # [FEAT] 监控 execute_cypher 工具调用——记录真实返回值
                    if event.get("type") == "tool_call" and event.get("tool") == "execute_cypher":
                        route_logger.info("[TOOL_CALL] execute_cypher", extra={"args": event.get("args", {})})
                    elif event.get("type") == "tool_result" and event.get("tool") == "execute_cypher":
                        result_str = str(event.get("result", ""))[:500]
                        route_logger.info("[TOOL_RESULT] execute_cypher", extra={"result": result_str})

                    if event.get("type") == "content":
                        runtime_answer.append(str(event.get("content", "")))
                    elif event.get("type") == "error":
                        runtime_error = str(event.get("error", ""))
                    if runtime_run_id:
                        try:
                            runtime_sequence += await record_stream_event(
                                runtime_run_id, runtime_scene_id, request.chat_id, event, runtime_sequence
                            )
                        except Exception:
                            pass
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

            if runtime_run_id:
                try:
                    await finish_run(
                        run_id=runtime_run_id, scene_id=runtime_scene_id, chat_id=request.chat_id,
                        started_at=runtime_started_at, assistant_message="".join(runtime_answer), error_message=runtime_error,
                    )
                except Exception:
                    pass
            yield "data: [DONE]\n\n"
        except asyncio.CancelledError:
            if runtime_run_id:
                try:
                    await finish_run(
                        run_id=runtime_run_id, scene_id=runtime_scene_id, chat_id=request.chat_id,
                        started_at=runtime_started_at, assistant_message="".join(runtime_answer),
                        error_message="客户端中断对话", final_status="CANCELLED",
                    )
                except Exception:
                    pass
            raise
        except Exception as e:
            runtime_error = str(e)
            if runtime_run_id:
                try:
                    await finish_run(
                        run_id=runtime_run_id, scene_id=runtime_scene_id, chat_id=request.chat_id,
                        started_at=runtime_started_at, assistant_message="".join(runtime_answer), error_message=runtime_error,
                    )
                except Exception:
                    pass
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
