"""
推理机 SSE 流式接口
-------------------
POST /api/v1/reasoning/run     → 启动推理（SSE 流式推送 4 步日志）
GET  /api/v1/reasoning/nodes   → 搜索起点节点
GET  /api/v1/reasoning/rules   → 获取可用推理规则列表
"""

import asyncio
import json as _json
from typing import AsyncIterator

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/reasoning", tags=["Reasoning"])

# 注册表单例 — 懒初始化
_registry = None


def _get_registry():
    global _registry
    if _registry is None:
        from business.reasoning.forward_reason.rules import RuleRegistry
        _registry = RuleRegistry.with_defaults()
    return _registry


# ============================================================
# 请求模型
# ============================================================

class RunReasoningRequest(BaseModel):
    init_node_id: str = Field(..., description="初始节点 snowflake_id（必填）")
    copy_version: str = Field(default="", alias="cope_version", description="副本版本号（空则自动生成）")
    confidence_threshold: float = Field(default=0.5, ge=0.01, le=1.0, description="置信度阈值")
    rules: list[str] = Field(default_factory=list, description="启用的规则名称列表（空=全部启用）")
    scene_id: str = Field(default="", description="当前场景 ID；提供时仅允许该场景配置的节点与规则")
    max_depth: int = Field(default=10, ge=1, le=50, description="最大推理深度")

    class Config:
        populate_by_name = True


# ============================================================
# SSE 流式推理
# ============================================================

@router.post("/run")
async def reasoning_run(body: RunReasoningRequest, request: Request):
    """
    启动图推理机，SSE 流式推送推理日志。全链路模式 BFS 全展开。
    """
    from business.reasoning.forward_reason.forward_target_chain_reason import walk_edge_chain_by_mode

    scene_rules = body.rules or None
    if body.scene_id:
        from business.scene_runtime import get_scene_runtime_config
        try:
            config = get_scene_runtime_config(body.scene_id)
        except ValueError as exc:
            return StreamingResponse(iter([f"data: {_json.dumps({'step': 0, 'event': 'error', 'message': str(exc), 'data': {}})}\n\n"]), media_type="text/event-stream")
        if not config["enabled"]:
            return StreamingResponse(iter([f"data: {_json.dumps({'step': 0, 'event': 'error', 'message': '当前场景已关闭，不能执行推理', 'data': {}})}\n\n"]), media_type="text/event-stream")
        if str(body.init_node_id) not in config["node_ids"]:
            return StreamingResponse(iter([f"data: {_json.dumps({'step': 0, 'event': 'error', 'message': '起始节点未配置到当前场景', 'data': {}})}\n\n"]), media_type="text/event-stream")
        scene_rules = config["rules"]

    async def _stream():
        # Create the audit run only when Starlette actually begins consuming SSE.
        # A client that disconnects before iteration must not leave a RUNNING row.
        from business.governance import append_inference_proof, finish_inference_run, start_inference_run
        run_id = await asyncio.to_thread(
            start_inference_run, "forward_reason", body.dict(by_alias=True), body.scene_id, body.copy_version,
        )
        runtime_run_id = ""
        runtime_started_at = 0.0
        runtime_sequence = 2
        try:
            from business.runtime_log import start_reasoner_run
            from gateway.middleware.auth import get_runtime_log_actor

            login_user, org_department = await get_runtime_log_actor(request)
            runtime_run_id, runtime_started_at = await start_reasoner_run(
                scene_id=body.scene_id, page_path="/reasoning", request_payload=body.dict(by_alias=True),
                login_user=login_user, org_department=org_department,
            )
        except Exception:
            pass
        final_status = "FAILED"
        final_error = ""
        try:
            async for event in walk_edge_chain_by_mode(
                copy_version=body.copy_version,
                cope_mode="02",
                init_node_id=body.init_node_id,
                confidence_threshold=body.confidence_threshold,
                rules=scene_rules,
            ):
                payload = {"run_id": run_id, "step": event.step, "event": event.event,
                           "message": event.message, "data": event.data}
                await asyncio.to_thread(append_inference_proof, run_id, event.step, event.event, event.message, event.data)
                if runtime_run_id:
                    try:
                        from business.runtime_log import record_reasoner_event
                        await record_reasoner_event(runtime_run_id, body.scene_id, event.event, event.message, event.data, runtime_sequence)
                        runtime_sequence += 1
                    except Exception:
                        pass
                if event.event == "error":
                    final_status = "FAILED"
                    final_error = event.message
                data = _json.dumps(payload, ensure_ascii=False, default=str)
                yield f"data: {data}\n\n"
            if final_status != "FAILED":
                final_status = "SUCCEEDED"
        except asyncio.CancelledError:
            final_status = "CANCELLED"
            final_error = "客户端取消推理流"
            raise
        except Exception as e:
            # 证据写入失败时不再重试写入：终态与错误原因由 finish_inference_run 落库。
            final_status = "FAILED"
            final_error = str(e)
            payload = {"run_id": run_id, "step": 0, "event": "error", "message": str(e), "data": {}}
            yield f"data: {_json.dumps(payload, ensure_ascii=False)}\n\n"
        finally:
            await asyncio.shield(asyncio.to_thread(finish_inference_run, run_id, final_status, final_error))
            if runtime_run_id:
                try:
                    from business.runtime_log import finish_reasoner_run
                    await asyncio.shield(finish_reasoner_run(
                        run_id=runtime_run_id, scene_id=body.scene_id, started_at=runtime_started_at,
                        final_status=final_status, error_message=final_error,
                    ))
                except Exception:
                    pass

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


# ============================================================
# 固定边链推理
# ============================================================

class EdgeChainReasoningRequest(BaseModel):
    copy_version: str = Field(default="", alias="cope_version", description="副本版本号")
    confidence_threshold: float = Field(default=0.5, ge=0.01, le=1.0)
    edge_chain: list[int] = Field(..., min_length=1, description="固定边链（原始边 snowflake_id 列表，种子=第一条边的源节点）")
    rules: list[str] = Field(default_factory=list)

    class Config:
        populate_by_name = True


async def _edge_chain_sse_generator(
    request: EdgeChainReasoningRequest, run_id: str, runtime_run_id: str = "", runtime_started_at: float = 0.0,
) -> AsyncIterator[str]:
    """SSE 流式生成边链推理事件。先构建路径 → 再走四步流水线。"""
    from business.reasoning.forward_reason.forward_target_chain_reason import (
        ChainReasoningEngine,
        build_path_from_edge_chain,
    )

    from business.reasoning.forward_reason.rules import RuleRegistry
    from business.governance import append_inference_proof, finish_inference_run
    final_status = "FAILED"
    final_error = ""
    runtime_sequence = 2
    try:
        # Step 0: edge_chain → path_nodes + path_edges。此步骤也必须落入 finally。
        path_nodes, path_edges = await build_path_from_edge_chain(request.edge_chain)
        if not path_nodes:
            message = "无法从 edge_chain 构建路径节点"
            await asyncio.to_thread(append_inference_proof, run_id, 0, "error", message, {})
            if runtime_run_id:
                try:
                    from business.runtime_log import record_reasoner_event
                    await record_reasoner_event(runtime_run_id, "", "error", message, {}, 2)
                except Exception:
                    pass
            final_error = message
            yield f"data: {_json.dumps({'run_id': run_id, 'step': 0, 'event': 'error', 'message': message, 'data': {}}, ensure_ascii=False)}\n\n"
            return
        registry = RuleRegistry.with_defaults()
        engine = ChainReasoningEngine(registry=registry, confidence_threshold=request.confidence_threshold)
        async for event in engine.walk_edge_chain(
            path_nodes=path_nodes,
            path_edges=path_edges,
            copy_version=request.copy_version,
            rules=request.rules or None,
        ):
            payload = {"run_id": run_id, "step": event.step, "event": event.event,
                       "message": event.message, "data": event.data}
            await asyncio.to_thread(append_inference_proof, run_id, event.step, event.event, event.message, event.data)
            if runtime_run_id:
                try:
                    from business.runtime_log import record_reasoner_event
                    await record_reasoner_event(runtime_run_id, "", event.event, event.message, event.data, runtime_sequence)
                    runtime_sequence += 1
                except Exception:
                    pass
            if event.event == "error":
                final_status = "FAILED"
                final_error = event.message
            data = _json.dumps(payload, ensure_ascii=False, default=str)
            yield f"data: {data}\n\n"
        if final_status != "FAILED":
            final_status = "SUCCEEDED"
    except asyncio.CancelledError:
        final_status = "CANCELLED"
        final_error = "客户端取消推理流"
        raise
    except Exception as e:
        # 证据写入失败时不再重试写入：终态与错误原因由 finish_inference_run 落库。
        final_status = "FAILED"
        final_error = str(e)
        yield f"data: {_json.dumps({'run_id': run_id, 'step': 0, 'event': 'error', 'message': str(e), 'data': {}}, ensure_ascii=False)}\n\n"
    finally:
        await asyncio.shield(asyncio.to_thread(finish_inference_run, run_id, final_status, final_error))
        if runtime_run_id:
            try:
                from business.runtime_log import finish_reasoner_run
                await asyncio.shield(finish_reasoner_run(
                    run_id=runtime_run_id, scene_id="", started_at=runtime_started_at,
                    final_status=final_status, error_message=final_error,
                ))
            except Exception:
                pass


@router.post("/walk-edge-chain")
async def reasoning_walk_edge_chain(body: EdgeChainReasoningRequest, request: Request):
    """固定边链推理 — 按 edge_chain 指定的边 snowflake_id 列表逐边推理。

    请求示例:
      {"cope_version": "xxx",
       "edge_chain": [869266704121860096, 869266704121860097]}
    """
    async def _stream() -> AsyncIterator[str]:
        # Match the lifecycle of the forward-reason endpoint: no persisted run
        # exists until the response body is actually consumed.
        from business.governance import start_inference_run
        run_id = await asyncio.to_thread(start_inference_run, "edge_chain_reason", body.dict(by_alias=True), "", body.copy_version)
        runtime_run_id = ""
        runtime_started_at = 0.0
        try:
            from business.runtime_log import start_reasoner_run
            from gateway.middleware.auth import get_runtime_log_actor

            login_user, org_department = await get_runtime_log_actor(request)
            runtime_run_id, runtime_started_at = await start_reasoner_run(
                scene_id="", page_path="/reasoning", request_payload=body.dict(by_alias=True),
                login_user=login_user, org_department=org_department,
            )
        except Exception:
            pass
        async for event in _edge_chain_sse_generator(body, run_id, runtime_run_id, runtime_started_at):
            yield event
    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


# ============================================================
# 节点搜索
# ============================================================

@router.get("/nodes")
async def reasoning_search_nodes(
    keyword: str = Query(default="", description="搜索关键词（code/name/ont_type）"),
    limit: int = Query(default=50, ge=1, le=200),
):
    """
    搜索可用的推理起点节点。
    返回: [{id, labels, props}]
    """
    from business.reasoning.forward_reason.graph_ops import search_nodes
    nodes = await search_nodes(keyword, limit)
    return {"count": len(nodes), "nodes": nodes}


# ============================================================
# 规则列表
# ============================================================

@router.get("/rules")
async def reasoning_list_rules():
    """
    获取所有可用的推理规则。
    返回: [{name, description, enabled}]
    """
    reg = _get_registry()
    return {
        "rules": [
            {
                "name": r.name,
                "description": r.description,
                "enabled": r.enabled,
                "precondition_key": r.precondition_key,
                "effect_key": getattr(r, "effect_key", ""),
                "confidence_threshold": r.confidence_threshold,
            }
            for r in reg.rules.values()
        ]
    }


# ============================================================
# DSL 语言测试 API（推理机调试专用）
# ============================================================

class DslTestRequest(BaseModel):
    expr: str = Field(..., description="DSL 表达式字符串")
    props: dict = Field(default_factory=dict, description="节点属性（模拟 copy_props）")
    copy_version: str = Field(default="", description="副本 ID")


@router.post("/dsl-test")
async def dsl_test_execute(body: DslTestRequest):
    """执行 DSL 表达式，返回结果和类型信息。推理机语言调试专用。"""
    from business.ontoL_languages_dsl.lang_classifier import execute

    r = await execute(body.expr, None, body.props, body.copy_version)
    return {
        "expr": body.expr,
        "props": body.props,
        "result": r.val,
        "msg": r.msg,
        "result_type": type(r.val).__name__,
        "result_repr": repr(r.val),
    }


# ═══════════════════════════════════════════════════════════════
# 语法校验 API — 纯静态校验，不走数据库
# ═══════════════════════════════════════════════════════════════

@router.post("/dsl-validate")
async def dsl_validate(body: dict):
    """[FEAT] DSL 语法校验 — 纯静态字符串解析，不访问图数据库。

    请求: {"expr": "$n(\"Person\").filter(\"[age>18]\").count()"}
    响应: {"ok": true, "errors": [], "warnings": []}

    支持的 DSL 类型:
      - 链式: $n(...).method().method() > N
      - 当前节点: $.attr("key") > N
      - 简单表达式: key > N, hasProperty:key
    """
    from business.ontoL_languages_dsl.syntax_validator import validate as validateSyntax

    expr = (body or {}).get("expr", "").strip()
    if not expr:
        return {"ok": False, "errors": [{"message": "表达式为空", "position": 0}]}

    result = validateSyntax(expr)
    return {
        "ok": result.ok,
        "errors": [{"message": e.message, "position": e.position, "suggestion": e.suggestion}
                   for e in result.errors],
        "warnings": [{"message": w.message, "position": w.position, "suggestion": w.suggestion}
                    for w in result.warnings],
    }
