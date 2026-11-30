"""
全自动导入四步管线编排器
=======================
提供四步流水线的一体化执行: classify → cascade+edge+graph → attributes → review

支持两种模式:
  1. SSE 流式: agentic_import_pipeline_sse(filename, model, ...) -> AsyncIterator[dict]
  2. 批量收集: agentic_import_pipeline(filename, model, ...) -> dict

SSE 事件格式:
  {"step": N, "event": "step_start"|"step_end"|"log"|"error"|"pipeline_start"|"pipeline_end",
   "message": "...", "data": {...}}
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import AsyncIterator


# ═══════════════════════════════════════════════════════════════════════════
# 上下文
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class AutoImportContext:
    """全自动导入流水线共享上下文。"""
    filename: str = ""
    model: str = ""
    scene_ids: list[str] = field(default_factory=list)
    copy_version: str = ""
    confidence_threshold: float = 0.5
    rules: list[str] | None = None
    # 中间结果
    classify_result: dict | None = None
    template_result: dict | None = None
    attribute_result: dict | None = None
    connect_result: dict | None = None
    review_result: dict | None = None


# ═══════════════════════════════════════════════════════════════════════════
# 辅助
# ═══════════════════════════════════════════════════════════════════════════

def _generate_copy_version(filename: str) -> str:
    """从文件名 + UTC 时间戳生成默认 copy_version。"""
    safe_name = filename.rsplit(".", 1)[0] if "." in filename else filename
    safe_name = "".join(c if c.isalnum() or c in "_-" else "_" for c in safe_name)
    from business.tool.dateUtils import DateUtils
    ts = DateUtils.compact()
    ts = ts[:8] + "_" + ts[8:]  # DateUtils.compact → "YYYYMMDDHHMMSS" → "YYYYMMDD_HHMMSS"
    return f"{safe_name}_{ts}"


def _sse_event(step: int, event: str, message: str, data: dict | None = None) -> dict:
    """构建标准 SSE 事件字典。"""
    return {"step": step, "event": event, "message": message, "data": data or {}}


# ═══════════════════════════════════════════════════════════════════════════
# Batch 模式
# ═══════════════════════════════════════════════════════════════════════════

async def agentic_import_pipeline(
    filename: str,
    model: str = "",
    scene_ids: list[str] | None = None,
    copy_version: str = "",
    confidence_threshold: float = 0.5,
    rules: list[str] | None = None,
) -> dict:
    """全自动导入四步流水线 — 批量收集模式。

    Returns:
        {ok, filename, copy_version, steps[], total_time_ms}
    """
    import time as _time
    t0 = _time.time()

    scene_ids = scene_ids or []
    if not copy_version:
        copy_version = _generate_copy_version(filename)

    steps: list[dict] = []
    ctx = AutoImportContext(
        filename=filename, model=model, scene_ids=scene_ids,
        copy_version=copy_version, confidence_threshold=confidence_threshold,
        rules=rules,
    )

    # ── Step 1: 本体要素识别与分类 ──
    try:
        from business.upload.auto_import.step1_classify import classify_ontology_elements
        ctx.classify_result = await classify_ontology_elements(filename, model)
        steps.append({"step": 1, "name": "本体要素识别与分类", "status": "ok",
                       "data": {"entity_count": ctx.classify_result.get("entity_count", 0),
                                "relationship_count": ctx.classify_result.get("relationship_count", 0),
                                "type_counts": ctx.classify_result.get("type_counts", {})}})
    except Exception as e:
        steps.append({"step": 1, "name": "本体要素识别与分类", "status": "error",
                       "data": {"error": str(e)}})
        return {"ok": False, "filename": filename, "copy_version": copy_version,
                "steps": steps, "total_time_ms": int((_time.time() - t0) * 1000)}

    entities = ctx.classify_result.get("entities", [])
    relationships = ctx.classify_result.get("relationships", [])
    conflict_entities = ctx.classify_result.get("conflict_entities", [])

    # ── 冲突实体写入审计日志（状态 00=待审核）──
    conflict_audit_count = 0
    if conflict_entities:
        try:
            from business.audit import submit_audit
            import json as _json
            # 按实体名收集关联关系
            for ce in conflict_entities:
                nm = (ce.get("name") or "").strip()
                # 找出该实体作为 start 或 end 的所有关系
                my_rels = [
                    r for r in relationships
                    if (r.get("start_node_id") or "").strip() == nm
                    or (r.get("end_node_id") or "").strip() == nm
                ]
                snapshot = _json.dumps({
                    "entity": ce,
                    "relationships": my_rels,
                    "conflict_reason": ce.get("_conflict_reason", ""),
                    "existing_ont_type": (ce.get("_existing_props", {}).get("ont_type") or ""),
                    "existing_node_id": ce.get("_existing_node_id", ""),
                }, ensure_ascii=False, default=str)
                submit_audit(
                    node_id=str(ce.get("_existing_node_id", "")),
                    batch_id=copy_version,
                    input_snapshot=snapshot,
                    trigger_source="AUTO_IMPORT",
                    prompt_template="ont_type 冲突: LLM 识别与图数据库已有不一致，需人工审批",
                    audit_status="00",  # AUDIT_STATUS_PENDING
                    create_user="agentic_pipeline",
                )
                conflict_audit_count += 1
            steps.append({"step": 1, "name": "冲突实体已提交审核",
                           "status": "warning",
                           "data": {"conflict_count": conflict_audit_count,
                                    "message": f"{conflict_audit_count} 个冲突实体已写入审核表，需人工到审核记录页审批"}})
        except Exception as e:
            steps.append({"step": 1, "name": "冲突实体写入审核表", "status": "error",
                           "data": {"error": str(e)}})

    if not entities:
        steps.append({"step": 1, "name": "流程结束", "status": "skipped",
                       "data": {"reason": "无实体" if not conflict_entities else "全部冲突，已提交审核"}})
        for s in range(2, 5):
            steps.append({"step": s, "name": "", "status": "skipped", "data": {"reason": "无实体"}})
        return {"ok": True, "filename": filename, "copy_version": copy_version,
                "steps": steps, "total_time_ms": int((_time.time() - t0) * 1000)}

    # ── Step 2: 级联链关联 + 异常链接 + 边属性填充 + 图查重 ──
    try:
        from business.upload.auto_import.step2_template import build_templates_and_check_graph
        ctx.template_result = await build_templates_and_check_graph(entities, relationships, filename, model)
        # Step 2 可能补了新关系
        relationships = ctx.template_result.get("relationships", relationships)
        steps.append({"step": 2, "name": "级联链关联+边属性+图查重", "status": "ok",
                       "data": {"graph_stats": ctx.template_result.get("graph_stats", {}),
                                "edge_stats": ctx.template_result.get("edge_stats", {}),
                                "cascade_linking": ctx.template_result.get("cascade_linking", {})}})
    except Exception as e:
        ctx.template_result = {"entities": entities, "domain_stats": {}, "graph_stats": {}}
        steps.append({"step": 2, "name": "级联链关联+边属性+图查重", "status": "error",
                       "data": {"error": str(e)}})

    # ── Step 3: 属性填写 ──
    try:
        from business.upload.auto_import.step3_attributes import fill_entity_attributes
        ctx.attribute_result = await fill_entity_attributes(entities, model)
        steps.append({"step": 3, "name": "属性填写", "status": "ok",
                       "data": {"filled_count": ctx.attribute_result.get("filled_count", 0),
                                "type_counts": ctx.attribute_result.get("type_counts", {})}})
    except Exception as e:
        ctx.attribute_result = {"entities": entities, "filled_count": 0, "fill_log": []}
        steps.append({"step": 3, "name": "属性填写", "status": "error",
                       "data": {"error": str(e)}})

    # ── Step 4: 审查 + 导入 + 审计 ──
    try:
        from business.upload.auto_import.step4_review import review_import_and_audit
        ctx.review_result = await review_import_and_audit(
            entities, relationships, filename, model, copy_version,
        )
        steps.append({"step": 4, "name": "审查+导入+审计", "status": "ok",
                       "data": {"nodes_created": ctx.review_result.get("nodes_created", 0),
                                "edges_created": ctx.review_result.get("edges_created", 0),
                                "audit_count": ctx.review_result.get("audit_count", 0),
                                "review_status": ctx.review_result.get("review_status", "")}})
    except Exception as e:
        steps.append({"step": 4, "name": "审查+导入+审计", "status": "error",
                       "data": {"error": str(e)}})
        return {"ok": False, "filename": filename, "copy_version": copy_version,
                "steps": steps, "total_time_ms": int((_time.time() - t0) * 1000)}

    return {"ok": True, "filename": filename, "copy_version": copy_version,
            "steps": steps, "total_time_ms": int((_time.time() - t0) * 1000)}


# ═══════════════════════════════════════════════════════════════════════════
# SSE 流式模式
# ═══════════════════════════════════════════════════════════════════════════

async def agentic_import_pipeline_sse(
    filename: str,
    model: str = "",
    scene_ids: list[str] | None = None,
    copy_version: str = "",
    confidence_threshold: float = 0.5,
    rules: list[str] | None = None,
) -> AsyncIterator[dict]:
    """全自动导入四步流水线 — SSE 流式模式。

    每个步骤 yield 标准事件字典: {step, event, message, data}
    """
    import time as _time
    from business.upload.auto_import.step1_classify import classify_ontology_elements
    from business.upload.auto_import.step2_template import build_templates_and_check_graph
    from business.upload.auto_import.step3_attributes import fill_entity_attributes
    from business.upload.auto_import.step4_review import review_import_and_audit

    t0 = _time.time()
    scene_ids = scene_ids or []
    if not copy_version:
        copy_version = _generate_copy_version(filename)

    # ── pipeline_start ──
    yield _sse_event(0, "pipeline_start",
        f"=== 全自动导入开始 | 文件: {filename} | 副本: {copy_version}",
        {"filename": filename, "copy_version": copy_version})

    # ── Step 1: 本体要素识别与分类 ──
    yield _sse_event(1, "step_start",
        "Step 1/4: 本体要素识别与分类 — 全文 LLM 分类...")
    try:
        classify_result = await classify_ontology_elements(filename, model)
        ec = classify_result.get("entity_count", 0)
        rc = classify_result.get("relationship_count", 0)

        # 输出分类日志
        for log_entry in classify_result.get("classification_log", []):
            entity = log_entry.get("entity", "")
            reason = log_entry.get("reason", "")
            if entity and reason:
                yield _sse_event(1, "log",
                    f"要素识别和分类: {entity}，{reason}")

        yield _sse_event(1, "step_end",
            f"Step 1 完成 — 识别 {ec} 个实体, {rc} 条关系",
            {"entity_count": ec, "relationship_count": rc,
             "type_counts": classify_result.get("type_counts", {})})
    except Exception as e:
        yield _sse_event(1, "error", f"Step 1 失败: {e}", {"error": str(e)})
        yield _sse_event(0, "pipeline_end", "=== 全自动导入中止 (Step 1 失败)",
                         {"total_time_ms": int((_time.time() - t0) * 1000)})
        return

    entities = classify_result.get("entities", [])
    relationships = classify_result.get("relationships", [])
    conflict_entities = classify_result.get("conflict_entities", [])

    # ── 冲突实体写入审计日志（状态 00=待审核）──
    if conflict_entities:
        yield _sse_event(1, "log",
            f"⚠️ 检测到 {len(conflict_entities)} 个 ont_type 冲突实体，已提交审核")
        try:
            from business.audit import submit_audit
            import json as _json
            for ce in conflict_entities:
                nm = (ce.get("name") or "").strip()
                # 找出该实体作为 start 或 end 的所有关系
                my_rels = [
                    r for r in relationships
                    if (r.get("start_node_id") or "").strip() == nm
                    or (r.get("end_node_id") or "").strip() == nm
                ]
                snapshot = _json.dumps({
                    "entity": ce,
                    "relationships": my_rels,
                    "conflict_reason": ce.get("_conflict_reason", ""),
                    "existing_ont_type": (ce.get("_existing_props", {}).get("ont_type") or ""),
                    "existing_node_id": ce.get("_existing_node_id", ""),
                }, ensure_ascii=False, default=str)
                submit_audit(
                    node_id=str(ce.get("_existing_node_id", "")),
                    batch_id=copy_version,
                    input_snapshot=snapshot,
                    trigger_source="AUTO_IMPORT",
                    prompt_template="ont_type 冲突: LLM 识别与图数据库已有不一致，需人工审批",
                    audit_status="00",  # AUDIT_STATUS_PENDING
                    create_user="agentic_pipeline",
                )
                yield _sse_event(1, "log",
                    f"冲突实体已提交审核: {nm}（{ce.get('_conflict_reason', '')}）")
            yield _sse_event(1, "log",
                f"→ 共 {len(conflict_entities)} 个冲突实体已写入 ontol_audit_log，请到审核记录页审批")
        except Exception as e:
            yield _sse_event(1, "error", f"冲突实体写入审核表失败: {e}")

    if not entities:
        msg = "无实体" if not conflict_entities else "全部实体存在冲突，已提交审核"
        yield _sse_event(0, "pipeline_end",
            f"=== 全自动导入完成 ({msg})", {"total_time_ms": int((_time.time() - t0) * 1000)})
        return

    # ── Step 2: 级联链关联 + 异常链接 + 边属性填充 + 图查重 ──
    yield _sse_event(2, "step_start",
        "Step 2/4: 级联链关联 + 边属性填充 + 图数据库查重...")
    try:
        template_result = await build_templates_and_check_graph(entities, relationships, model)
        # Step 2 可能补了新关系
        relationships = template_result.get("relationships", relationships)

        # 级联链日志
        for ci in template_result.get("cascade_linking", {}).get("cascade_chain", []):
            if ci.get("status") == "auto_linked":
                yield _sse_event(2, "log",
                    f"自动补边: {ci.get('from_type','')} → {ci.get('rel_type','')} → {ci.get('to_type','')}")

        # 边属性统计
        es = template_result.get("edge_stats", {})
        if es:
            yield _sse_event(2, "log",
                f"边属性填充: 共 {es.get('total',0)} 条边")

        # 图查重日志
        for log_entry in template_result.get("graph_log", []):
            nm = log_entry.get("entity_name", "")
            st = log_entry.get("status", "")
            reason = log_entry.get("reason", "")
            if st == "existing":
                yield _sse_event(2, "log", f"修改节点: {reason}")
            else:
                yield _sse_event(2, "log", f"新增节点: {reason}")

        gs = template_result.get("graph_stats", {})
        yield _sse_event(2, "step_end",
            f"Step 2 完成 — 新增 {gs.get('new', 0)} 个节点, 修改 {gs.get('existing', 0)} 个节点, "
            f"边 {es.get('total',0)} 条",
            {"graph_stats": gs, "edge_stats": es})
    except Exception as e:
        yield _sse_event(2, "error", f"Step 2 失败（继续）: {e}", {"error": str(e)})

    # ── Step 3: 属性填写 ──
    yield _sse_event(3, "step_start",
        "Step 3/4: 属性填写 — LLM 根据模板理解填写属性值...")
    try:
        attribute_result = await fill_entity_attributes(entities, model)
        filled = attribute_result.get("filled_count", 0)

        # 属性填写日志
        for log_entry in attribute_result.get("fill_log", []):
            nm = log_entry.get("entity_name", "")
            filled_fields = log_entry.get("filled_fields", [])
            key_filled = log_entry.get("key_attrs_filled", [])
            if filled_fields:
                detail = f"共 {len(filled_fields)} 个: {filled_fields[:6]}"
                if key_filled:
                    detail = f"🎯关键: {key_filled} | {detail}"
                yield _sse_event(3, "log",
                    f"属性填写: 实体「{nm}」{detail}")

        yield _sse_event(3, "step_end",
            f"Step 3 完成 — 填写 {filled} 个属性值",
            {"filled_count": filled, "type_counts": attribute_result.get("type_counts", {})})

        # 业务模板生成日志
        for dlog in attribute_result.get("domain_log", []):
            detail = dlog.get("detail", "")
            if detail:
                yield _sse_event(3, "log", f"业务模板: {detail}")

        dt_count = len(attribute_result.get("domain_templates", []))
        if dt_count:
            yield _sse_event(3, "log",
                f"业务模板生成: 共 {dt_count} 个模板写入 ontol_domain_model")
    except Exception as e:
        yield _sse_event(3, "error", f"Step 3 失败（继续）: {e}", {"error": str(e)})

    # ── Step 4: 审查 + 导入 + 审计 ──
    yield _sse_event(4, "step_start",
        "Step 4/4: 最终审查与优化 — LLM审查 + 导入图数据库 + 审计日志...")
    try:
        review_result = await review_import_and_audit(
            entities, relationships, filename, model, copy_version,
        )

        # 审查日志
        for note in review_result.get("review_notes", []):
            sev = note.get("severity", "info")
            target = note.get("target", "")
            msg = note.get("message", "")
            yield _sse_event(4, "log",
                f"审查通过及入库: [{sev}] {target}: {msg}")

        nc = review_result.get("nodes_created", 0)
        ec = review_result.get("edges_created", 0)
        ac = review_result.get("audit_count", 0)
        yield _sse_event(4, "step_end",
            f"Step 4 完成 — {nc} 节点/{ec} 边已入库，审计记录 {ac} 条",
            {"nodes_created": nc, "edges_created": ec,
             "audit_count": ac, "review_status": review_result.get("review_status", "")})
    except Exception as e:
        yield _sse_event(4, "error", f"Step 4 失败: {e}", {"error": str(e)})
        yield _sse_event(0, "pipeline_end", "=== 全自动导入中止 (Step 4 失败)",
                         {"total_time_ms": int((_time.time() - t0) * 1000)})
        return

    # ── pipeline_end ──
    total_ms = int((_time.time() - t0) * 1000)
    yield _sse_event(0, "pipeline_end",
        f"=== 全自动导入完成 | 副本: {copy_version} | 总耗时: {total_ms}ms",
        {"copy_version": copy_version, "total_time_ms": total_ms})
