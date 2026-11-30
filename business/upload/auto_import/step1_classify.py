"""
Step 1 — 本体要素识别与分类（两次 LLM 调用）
=============================================
① 第一次调用: 实体识别与分类（智能文档结构化分析师）
② 第二次调用: 关系提取（Relation Ontology）
③ 代码层面分别去重，本体和边不混在一起

单入口: classify_ontology_elements(filename, model) -> dict
"""

from __future__ import annotations

from business.dynamic_constant.graph_status_const import (
    GRAPH_STATUS_NEW, GRAPH_STATUS_EXISTING, GRAPH_STATUS_CONFLICT,
)

import os as _os
import asyncio
from pathlib import Path
from typing import Any


async def _llm_classify_entities(llm, truncated: str) -> tuple[dict[str, dict], list[dict]]:
    """LLM 调用① — 实体识别与分类（Step 1a）。

    与关系提取并行执行。内部捕获异常并写入日志、不向上抛出，
    避免一个 LLM 调用失败拖垮并行的另一个调用。

    Args:
        llm: LangChain LLM 实例
        truncated: 截断后的文件文本

    Returns:
        (all_entities, classification_log)
        all_entities: {name: entity_dict} 全局去重后的实体容器
        classification_log: 分类日志列表
    """
    from business.upload.prompts import build_entity_classify_prompt
    from business.upload.parser import parse_entities_json
    from business.llm_manage.llm_service import translate_llm_error
    from langchain_core.messages import HumanMessage

    all_entities: dict[str, dict] = {}       # 实体容器，key = name 全局唯一
    classification_log: list[dict] = []

    try:
        entity_prompt = build_entity_classify_prompt()
        response = await llm.ainvoke([
            HumanMessage(content=entity_prompt),
            HumanMessage(content=f"请解析以下文本，识别并分类所有实体：\n\n{truncated}"),
        ])
        text = response.content if hasattr(response, "content") else str(response)
        entity_result = parse_entities_json(text)

        if entity_result.pop("_parse_error", None):
            classification_log.append(
                {"entity": "(全文)", "ont_type": "", "reason": "Step 1a 实体分类 — JSON 解析失败"}
            )
        else:
            # ── 代码去重: 实体按 name 去重 ──
            for ent in entity_result.get("entities", []):
                name = (ent.get("name") or "").strip()
                if not name:
                    continue
                ont_type = (ent.get("ont_type") or "").strip()
                dt = (ent.get("domain_type") or "").strip()
                dc = (ent.get("domain_code") or "").strip()
                props = ent.get("properties") or {}

                if name not in all_entities:
                    # 首次出现 → 保留
                    all_entities[name] = {
                        "name": name, "ont_type": ont_type,
                        "domain_type": dt, "domain_code": dc,
                        "type_name": "", "properties": props,
                    }
                    classification_log.append({
                        "entity": name, "ont_type": ont_type,
                        "reason": f"识别为 {ont_type}" + (f"（领域分类: {dt}）" if dt else ""),
                    })
                else:
                    # 同名实体 → 合并 properties，保留先出现的 ont_type（首次判断通常更准）
                    existing = all_entities[name]
                    existing["properties"].update(props)
                    classification_log.append({
                        "entity": name, "ont_type": existing["ont_type"],
                        "reason": f"同名去重: 忽略重复分类 {ont_type}，保留 {existing['ont_type']}",
                    })

    except Exception as e:
        err_msg = translate_llm_error(e)
        classification_log.append(
            {"entity": "(全文)", "ont_type": "", "reason": f"Step 1a 实体分类 — LLM 调用失败: {err_msg}"}
        )

    return all_entities, classification_log


async def _llm_extract_relations(llm, truncated: str) -> tuple[list[dict], list[dict]]:
    """LLM 调用② — 关系提取（Step 1b）。

    与实体分类并行执行。内部捕获异常并写入日志、不向上抛出。
    关系提取失败不阻断后续流程（实体已提取即可继续）。

    Args:
        llm: LangChain LLM 实例
        truncated: 截断后的文件文本

    Returns:
        (all_relationships, classification_log)
        all_relationships: 按三元组去重后的关系列表
        classification_log: 关系提取日志列表
    """
    from business.upload.prompts import build_relation_extract_prompt
    from business.upload.parser import parse_entities_json
    from business.llm_manage.llm_service import translate_llm_error
    from langchain_core.messages import HumanMessage

    all_relationships: list[dict] = []       # 边容器，与实体分离
    seen_rels: set[tuple] = set()            # 三元组去重集合
    classification_log: list[dict] = []

    try:
        relation_prompt = build_relation_extract_prompt()
        response = await llm.ainvoke([
            HumanMessage(content=relation_prompt),
            HumanMessage(content=f"请为以下文本中的实体提取关系：\n\n{truncated}"),
        ])
        text = response.content if hasattr(response, "content") else str(response)
        relation_result = parse_entities_json(text)

        if relation_result.pop("_parse_error", None):
            classification_log.append(
                {"entity": "(全文)", "ont_type": "", "reason": "Step 1b 关系提取 — JSON 解析失败"}
            )
        else:
            # ── 代码去重: 关系按三元组去重 ──
            for rel in relation_result.get("relationships", []):
                s = (rel.get("start_node_id") or rel.get("subject") or "").strip()
                p = (rel.get("type") or rel.get("predicate") or "").strip()
                o = (rel.get("end_node_id") or rel.get("object") or "").strip()
                if not s or not p or not o:
                    continue
                key = (s, p, o)
                if key not in seen_rels:
                    seen_rels.add(key)
                    rel_props = rel.get("properties") or {}
                    all_relationships.append({
                        "start_node_id": s, "type": p, "end_node_id": o,
                        "properties": rel_props,
                    })
                    classification_log.append({
                        "entity": f"{s} → {p} → {o}", "ont_type": p,
                        "reason": f"关系拼接: {s} → {p} → {o}",
                    })

    except Exception as e:
        err_msg = translate_llm_error(e)
        classification_log.append(
            {"entity": "(全文)", "ont_type": "", "reason": f"Step 1b 关系提取 — LLM 调用失败: {err_msg}"}
        )

    return all_relationships, classification_log


async def classify_ontology_elements(filename: str, model: str = "") -> dict[str, Any]:
    """[FEAT] Step 1: 两次 LLM 调用 — 实体分类 + 关系提取。

    流程:
      1. 文本提取（复用 parser.py）
      2. LLM 调用①: 实体识别与分类 → entities[]
      3. 代码去重: 实体按 name 去重（同名合并 properties，保留先出现的 ont_type）
      4. LLM 调用②: 关系提取 → relationships[]
      5. 代码去重: 关系按 (start_node_id, type, end_node_id) 三元组去重
      6. 合并结果 → 返回（本体和边各自独立，不混在一起）

    Returns:
        {filename, entity_count, relationship_count, type_counts,
         entities, relationships, classification_log}
    """
    from business.upload.parser import (
        extract_text_from_docx,
        extract_text_from_doc,
        extract_text_from_pdf,
        extract_text_from_xlsx,
        extract_text_from_xls,
    )
    from business.llm_manage.llm_service import get_llm

    # ── 1. 文本提取 ──
    upload_dir = Path("infrastructure/storage/uploads")
    safe_name = _os.path.basename(filename)
    file_path = upload_dir / safe_name

    if not file_path.exists():
        raise FileNotFoundError(f"File '{safe_name}' not found")

    suffix = file_path.suffix.lower()
    if suffix == ".docx":
        content = extract_text_from_docx(str(file_path))
    elif suffix == ".doc":
        content = extract_text_from_doc(str(file_path))
    elif suffix == ".pdf":
        content = extract_text_from_pdf(str(file_path))
    elif suffix == ".xlsx":
        content = extract_text_from_xlsx(str(file_path))
    elif suffix == ".xls":
        content = extract_text_from_xls(str(file_path))
    else:
        content = file_path.read_text(encoding="utf-8")

    if not content or not content.strip():
        return {
            "filename": safe_name, "entity_count": 0, "relationship_count": 0,
            "type_counts": {}, "entities": [], "relationships": [],
            "classification_log": [{"entity": "(全文)", "ont_type": "", "reason": "文件内容为空"}],
        }

    truncated = content[:12000]
    llm = get_llm(model)
    classification_log: list[dict] = []

    # [并行] Step 1 两次 LLM 调用并发执行 — 关系提取不依赖实体分类结果，
    # 各自内部捕获异常不向上抛出，串行变并行可省近一半 Step 1 耗时
    (all_entities, cls_log), (all_relationships, rel_log) = await asyncio.gather(
        _llm_classify_entities(llm, truncated),
        _llm_extract_relations(llm, truncated),
    )
    classification_log.extend(cls_log)
    classification_log.extend(rel_log)

    # ═══════════════════════════════════════════════════════════════════════
    # 3. 图查重 + 冲突检测 ──
    entities_list = list(all_entities.values())
    conflict_entities: list[dict] = []

    try:
        from business.reasoning.forward_reason.graph_ops import search_nodes_by_names
        # 按 name 批量查全图（不带 copy_version）
        entity_names = [e.get("name", "").strip() for e in entities_list if e.get("name", "").strip()]
        existing_nodes = await search_nodes_by_names(entity_names)

        clean_list: list[dict] = []
        for ent in entities_list:
            nm = (ent.get("name") or "").strip()
            llm_ont_type = (ent.get("ont_type") or "").strip()

            if nm in existing_nodes:
                existing = existing_nodes[nm]
                existing_ont_type = (existing.get("props", {}).get("ont_type") or "").strip()

                if existing_ont_type and llm_ont_type and existing_ont_type != llm_ont_type:
                    # ont_type 冲突 → 标记冲突，暂不参与后续管线
                    ent["_graph_status"] = GRAPH_STATUS_CONFLICT
                    ent["_existing_node_id"] = str(existing.get("snowflake_id"))
                    ent["_existing_props"] = existing.get("props", {})
                    ent["_conflict_reason"] = (
                        f"ont_type 冲突: LLM识别为 {llm_ont_type}, "
                        f"图数据库已有 {existing_ont_type}"
                    )
                    conflict_entities.append(ent)
                    classification_log.append({
                        "entity": nm, "ont_type": llm_ont_type,
                        "reason": (
                            f"⚠️ 本体冲突: LLM识别为 {llm_ont_type}，"
                            f"图中已有 {existing_ont_type} → 已提交审核"
                        ),
                    })
                else:
                    # ont_type 一致 → 标记为修改
                    ent["_graph_status"] = GRAPH_STATUS_EXISTING
                    ent["_existing_node_id"] = str(existing.get("snowflake_id"))
                    ent["_existing_props"] = existing.get("props", {})
                    clean_list.append(ent)
                    existing_keys = list(ent["_existing_props"].keys())[:10]
                    classification_log.append({
                        "entity": nm, "ont_type": llm_ont_type,
                        "reason": f"图中已有（修改），{len(existing_keys)} 个已有属性: {existing_keys}",
                    })
            else:
                # 图中无 → 新增
                ent["_graph_status"] = GRAPH_STATUS_NEW
                ent["_existing_node_id"] = ""
                ent["_existing_props"] = {}
                clean_list.append(ent)
                classification_log.append({
                    "entity": nm, "ont_type": llm_ont_type,
                    "reason": "图中未找到（新增）",
                })

        entities_list = clean_list

    except Exception as e:
        # 图数据库不可用 → 全部按新增处理
        classification_log.append({
            "entity": "(全文)", "ont_type": "",
            "reason": f"图查重失败（全部按新增处理）: {e}",
        })
        for ent in entities_list:
            ent["_graph_status"] = "new"
            ent["_existing_node_id"] = ""
            ent["_existing_props"] = {}
        conflict_entities = []

    # ── 4. 汇总 ──
    type_counts: dict[str, int] = {}
    for e in entities_list:
        t = e.get("ont_type", "M_ENTITY")
        type_counts[t] = type_counts.get(t, 0) + 1
    # 冲突实体也计入类型统计
    for e in conflict_entities:
        t = e.get("ont_type", "M_ENTITY")
        type_counts[t] = type_counts.get(t, 0) + 1

    return {
        "filename": safe_name,
        "entity_count": len(entities_list),
        "conflict_entity_count": len(conflict_entities),
        "relationship_count": len(all_relationships),
        "type_counts": type_counts,
        "entities": entities_list,
        "relationships": all_relationships,
        "conflict_entities": conflict_entities,
        "classification_log": classification_log,
    }
