"""
Step 2 — LLM 图谱构建 + 代码补边/填属性/图查重
=============================================
流程:
  ① LLM 调用: 输入 entities[] + 原始文档 → 按"图谱构建核心逻辑"链条拼接关系
  ② 代码去重: 关系按 (s, p, o) 三元组去重
  ③ 异常补边: M_EXCEPTION 没有 R_RAISES 连接的 → 代码自动补
  ④ 边属性填充: 每条边按模板填默认值 + 去空值
  ⑤ 图查重: 不带 copy_version，标记 新增/修改

单入口: build_templates_and_check_graph(entities, relationships, filename, model) -> dict
"""

from __future__ import annotations

from typing import Any

from business.ontology.system_fields import field_value

from business.dynamic_constant.graph_status_const import (
    GRAPH_STATUS_NEW, GRAPH_STATUS_EXISTING,
)


# ═══════════════════════════════════════════════════════════════════════════
# 边属性处理
# ═══════════════════════════════════════════════════════════════════════════

def _clean_edge_props(props: dict) -> dict:
    """清理边属性：去掉无意义值。"""
    meaningless = {None, "", " ", "-", "/", "null", "None", "—", "——", "无", "N/A", "n/a", "NA"}
    cleaned = {}
    for k, v in props.items():
        if not v and v != 0 and v != 0.0:
            continue
        if isinstance(v, str) and v.strip() in meaningless:
            continue
        cleaned[k] = v
    return cleaned


def _fill_edge_defaults(rel: dict) -> None:
    """为一条边填充默认属性值（所有边统一处理，不区分推理/大模型路由）。"""
    props = rel.setdefault("properties", {})

    if not props.get("required") and not isinstance(props.get("required"), bool):
        props["required"] = False
    if not field_value(props, "validationType"):
        props["ontoL_validationType"] = "Weak"
    props.setdefault("ontoL_description", "")


def _fill_edge_properties(relationships: list[dict]) -> dict[str, int]:
    """遍历所有边：填默认值 + 去空值。"""
    for rel in relationships:
        pred = str(rel.get("type") or "").strip()
        if not pred:
            continue

        _fill_edge_defaults(rel)
        rel["properties"] = _clean_edge_props(rel.get("properties", {}))

    return {"total": len(relationships)}


# ═══════════════════════════════════════════════════════════════════════════
# 异常补边: M_EXCEPTION 没有 R_RAISES → 代码自动补
# ═══════════════════════════════════════════════════════════════════════════

def _auto_link_exceptions(
    entities: list[dict],
    relationships: list[dict],
) -> tuple[list[dict], int]:
    """为 M_EXCEPTION 实体自动创建 R_RAISES 连接。

    检查每个 M_EXCEPTION：如果没有任何 R_RAISES 边（不论作起点还是终点），
    自动连接到最近的同域实体（优先 M_BEHAVIOR > M_RULE > M_ENTITY > M_ACTOR > M_QUALITY > M_SCENE）。
    """
    # 收集已有 R_RAISES 涉及的实体名
    raisers: set[str] = set()
    for rel in relationships:
        edge_type = (rel.get("type") or "").strip()
        if edge_type == "R_RAISES":
            s = (rel.get("start_node_id") or "").strip()
            o = (rel.get("end_node_id") or "").strip()
            if s:
                raisers.add(s)
            if o:
                raisers.add(o)

    exception_entities = [e for e in entities
                          if (e.get("ont_type") or "").strip() == "M_EXCEPTION"]

    priority_order = ["M_BEHAVIOR", "M_RULE", "M_ENTITY", "M_ACTOR", "M_QUALITY", "M_SCENE"]
    non_exceptions = [e for e in entities
                      if (e.get("ont_type") or "").strip() != "M_EXCEPTION"]
    non_exceptions.sort(key=lambda e: (
        priority_order.index(e.get("ont_type", "")) if e.get("ont_type", "") in priority_order else 99
    ))

    new_count = 0
    for exc in exception_entities:
        exc_name = (exc.get("name") or "").strip()
        if exc_name in raisers:
            continue

        exc_domain = (exc.get("domain_type") or "").strip()
        target = None
        if exc_domain:
            for ne in non_exceptions:
                if (ne.get("domain_type") or "").strip() == exc_domain:
                    target = ne
                    break
        if not target and non_exceptions:
            target = non_exceptions[0]

        if target:
            target_name = (target.get("name") or "").strip()
            relationships.append({
                "start_node_id": target_name,
                "type": "R_RAISES",
                "end_node_id": exc_name,
                "properties": {
                    "required": False,
                    "ontoL_validationType": "Weak",
                    "ontoL_description": f"{target_name} 引发异常 {exc_name}",
                },
                "_auto_created": True,
            })
            new_count += 1

    return relationships, new_count


# ═══════════════════════════════════════════════════════════════════════════
# 图查重: 不带 copy_version，标记 新增/修改
# ═══════════════════════════════════════════════════════════════════════════

async def _check_graph(entities: list[dict]) -> dict[str, Any]:
    """图数据库查重 — 不传 copy_version，按 name 查 Memgraph。

    已有节点 → _graph_status="existing" + _existing_props
    没有节点 → _graph_status="new"

    如果实体已由 Step 1 标记了 _graph_status，跳过重复查询。
    """
    graph_log: list[dict] = []
    existing_count = 0
    new_count = 0

    entity_names = [e.get("name", "").strip() for e in entities if e.get("name", "").strip()]
    if not entity_names:
        return {"graph_stats": {"existing": 0, "new": 0}, "graph_log": []}

    # Step 1 已标记（全自动导入管线在 Step 1 做了图查重）→ 直接复用
    already_marked = all(e.get("_graph_status") for e in entities if e.get("name", "").strip())
    if already_marked:
        for ent in entities:
            nm = (ent.get("name") or "").strip()
            st = ent.get("_graph_status", GRAPH_STATUS_NEW)
            if st == "existing":
                existing_count += 1
                graph_log.append({
                    "entity_name": nm, "status": "existing",
                    "reason": f"图中已有（修改），{len(ent.get('_existing_props', {}))} 个已有属性",
                })
            else:
                new_count += 1
                graph_log.append({"entity_name": nm, "status": "new", "reason": "图中未找到（新增）"})
        return {"graph_stats": {"existing": existing_count, "new": new_count},
                "graph_log": graph_log}

    existing_nodes: dict[str, dict] = {}
    try:
        from business.reasoning.forward_reason.graph_ops import search_nodes_by_names
        existing_nodes = await search_nodes_by_names(entity_names)
    except Exception:
        for ent in entities:
            nm = (ent.get("name") or "").strip()
            if nm:
                ent["_graph_status"] = GRAPH_STATUS_NEW
                ent["_existing_node_id"] = ""
                ent["_existing_props"] = {}
        return {"graph_stats": {"existing": 0, "new": len(entities)},
                "graph_log": [{"entity_name": e.get("name", ""), "status": "new",
                               "reason": "图数据库不可用，全部按新增"} for e in entities]}

    for ent in entities:
        nm = (ent.get("name") or "").strip()
        if nm in existing_nodes:
            ent["_graph_status"] = GRAPH_STATUS_EXISTING
            ent["_existing_node_id"] = existing_nodes[nm].get("snowflake_id")
            ent["_existing_props"] = existing_nodes[nm].get("props", {})
            existing_count += 1
            existing_keys = list(ent["_existing_props"].keys())[:15]
            graph_log.append({
                "entity_name": nm, "status": "existing",
                "reason": f"图中已有（修改），{len(existing_keys)} 个属性: {existing_keys}",
            })
        else:
            ent["_graph_status"] = GRAPH_STATUS_NEW
            ent["_existing_node_id"] = ""
            ent["_existing_props"] = {}
            new_count += 1
            graph_log.append({
                "entity_name": nm, "status": "new",
                "reason": "图中未找到（新增）",
            })

    return {"graph_stats": {"existing": existing_count, "new": new_count}, "graph_log": graph_log}


# ═══════════════════════════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════════════════════════

async def build_templates_and_check_graph(
    entities: list[dict],
    relationships: list[dict] | None = None,
    filename: str = "",
    model: str = "",
) -> dict[str, Any]:
    """[FEAT] Step 2: LLM 图谱构建 + 代码补边/填属性/图查重。

    流程:
      ① LLM: 输入 entities[] + 原始文档 → 按链条拼接关系
      ② 代码: 关系三元组去重
      ③ 代码: 异常实体无 R_RAISES 的 → 自动补边
      ④ 代码: 边属性模板填充 + 去空值
      ⑤ 图查重: 按 name 查 Memgraph（不带 copy_version），标记 新增/修改

    Returns:
        {entities, relationships, edge_stats, graph_stats, graph_log, construction_log}
    """
    import os as _os
    from pathlib import Path
    from business.upload.parser import parse_entities_json
    from business.upload.prompts import build_graph_construction_prompt
    from business.llm_manage.llm_service import get_llm, translate_llm_error
    from langchain_core.messages import HumanMessage

    relationships = list(relationships) if relationships else []
    construction_log: list[dict] = []

    # ── 读取原文 ──
    upload_dir = Path("infrastructure/storage/uploads")
    safe_name = _os.path.basename(filename) if filename else ""
    file_path = upload_dir / safe_name

    content = ""
    if file_path.exists():
        suffix = file_path.suffix.lower()
        if suffix == ".docx":
            from business.upload.parser import extract_text_from_docx
            content = extract_text_from_docx(str(file_path))
        elif suffix == ".doc":
            from business.upload.parser import extract_text_from_doc
            content = extract_text_from_doc(str(file_path))
        elif suffix == ".pdf":
            from business.upload.parser import extract_text_from_pdf
            content = extract_text_from_pdf(str(file_path))
        elif suffix == ".xlsx":
            from business.upload.parser import extract_text_from_xlsx
            content = extract_text_from_xlsx(str(file_path))
        elif suffix == ".xls":
            from business.upload.parser import extract_text_from_xls
            content = extract_text_from_xls(str(file_path))
        else:
            content = file_path.read_text(encoding="utf-8")

    truncated = content[:12000] if content else ""

    # ═══════════════════════════════════════════════════════════════════════
    # ① LLM 图谱构建
    # ═══════════════════════════════════════════════════════════════════════
    if entities and truncated:
        # 构建实体清单（只发名字和类型，LLM 已经知道这些）
        entity_lines = []
        for e in entities:
            nm = e.get("name", "")
            ot = e.get("ont_type", "")
            dt = e.get("domain_type", "")
            entity_lines.append(f"- {nm} (ont_type={ot}, domain={dt})")
        entity_list = "\n".join(entity_lines)

        try:
            llm = get_llm(model)
            prompt = build_graph_construction_prompt()
            response = await llm.ainvoke([
                HumanMessage(content=prompt),
                HumanMessage(
                    content=f"# 已识别的实体列表\n\n{entity_list}\n\n"
                            f"# 原始文档\n\n{truncated}\n\n"
                            f"请按核心流转链条拼接关系，只输出 JSON："
                ),
            ])
            text = response.content if hasattr(response, "content") else str(response)
            result = parse_entities_json(text)

            if not result.pop("_parse_error", None):
                # ── ② 代码去重: 关系按三元组去重 ──
                seen_rels: set[tuple] = {
                    (r.get("start_node_id", "").strip(),
                     r.get("type", "").strip(),
                     r.get("end_node_id", "").strip())
                    for r in relationships
                }

                llm_rel_count = 0
                for rel in result.get("relationships", []):
                    s = (rel.get("start_node_id") or rel.get("subject") or "").strip()
                    p = (rel.get("type") or rel.get("predicate") or "").strip()
                    o = (rel.get("end_node_id") or rel.get("object") or "").strip()
                    if not s or not p or not o:
                        continue
                    key = (s, p, o)
                    if key not in seen_rels:
                        seen_rels.add(key)
                        rel_props = rel.get("properties") or {}
                        relationships.append({
                            "start_node_id": s, "type": p, "end_node_id": o,
                            "properties": rel_props,
                        })
                        llm_rel_count += 1

                construction_log.append({
                    "status": "ok", "action": "LLM 图谱构建",
                    "detail": f"新增 {llm_rel_count} 条关系",
                })
            else:
                construction_log.append({
                    "status": "error", "action": "LLM 图谱构建",
                    "detail": "JSON 解析失败，使用 Step 1 原始关系",
                })
        except Exception as e:
            err_msg = translate_llm_error(e)
            construction_log.append({
                "status": "error", "action": "LLM 图谱构建",
                "detail": f"LLM 调用失败: {err_msg}",
            })

    # ═══════════════════════════════════════════════════════════════════════
    # ③ 代码补边: M_EXCEPTION 无 R_RAISES → 自动创建
    # ═══════════════════════════════════════════════════════════════════════
    relationships, auto_exception_count = _auto_link_exceptions(entities, relationships)
    if auto_exception_count:
        construction_log.append({
            "status": "ok", "action": "异常自动补边",
            "detail": f"为 {auto_exception_count} 个异常实体自动创建 R_RAISES 连接",
        })

    # ═══════════════════════════════════════════════════════════════════════
    # ④ 边属性填充
    # ═══════════════════════════════════════════════════════════════════════
    edge_stats = _fill_edge_properties(relationships)

    # ═══════════════════════════════════════════════════════════════════════
    # ⑤ 图查重
    # ═══════════════════════════════════════════════════════════════════════
    graph_result = await _check_graph(entities)

    return {
        "entities": entities,
        "relationships": relationships,
        "edge_stats": edge_stats,
        "graph_stats": graph_result.get("graph_stats", {}),
        "graph_log": graph_result.get("graph_log", []),
        "construction_log": construction_log,
    }
