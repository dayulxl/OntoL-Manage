"""
Step 3 — 属性填写 + 业务模板生成
===============================
① 属性填写: 按 ont_type 分组 → LLM 根据字段模板 + 原文填写属性值
② 业务模板: LLM 从已填属性的实体中抽象 ontol_domain_model 模板和字段
   → 调用 business.domain_model 通用服务写入 ontol_domain_model + ontol_domain_attr

⚠️ 只增改不删: 不删除任何已有属性
⚠️ 已有图节点: 已有属性原样保留，LLM 只补空字段

单入口: fill_entity_attributes(entities, model) -> dict
"""

from __future__ import annotations

from business.dynamic_constant.graph_status_const import GRAPH_STATUS_NEW, GRAPH_STATUS_EXISTING

from typing import Any

from business.ontology.system_fields import field_value

from common.utils.logger import get_logger

logger = get_logger(__name__)


async def fill_entity_attributes(
    entities: list[dict], model: str = "",
) -> dict[str, Any]:
    """[FEAT] Step 3: LLM 填写实体属性值。

    流程:
      1. 按 ont_type 分组
      2. 获取全量字段模板 (_field_template 已在 Step 2 写入)
      3. 已有节点: LLM只补空字段；新节点: LLM全量填写
      4. ⚠️ 不删除任何已有属性

    Returns:
        {entities, filled_count, fill_log}
    """
    from business.upload.prompts import build_fill_values_prompt
    from business.upload.parser import parse_entities_json
    from business.llm_manage.llm_service import get_llm
    from business.ontology import load_ontology_types
    from langchain_core.messages import HumanMessage

    llm = get_llm(model)

    filled_count = 0
    fill_log: list[dict] = []
    type_counts: dict[str, int] = {}

    # 按 ont_type 分组
    by_type: dict[str, list[dict]] = {}
    for ent in entities:
        ot = (ent.get("ont_type") or "M_ENTITY").strip()
        by_type.setdefault(ot, []).append(ent)

    all_types = load_ontology_types()

    for ont_type, group in by_type.items():
        type_name = ont_type
        for tid, tdef in all_types.items():
            if tdef.get("id") == ont_type:
                type_name = tdef.get("name", ont_type)
                break

        # 获取字段模板 — 优先用 Step 2 写入的 _field_template
        fields = group[0].get("_field_template") or {}
        if not fields:
            from business.upload.validation import get_merged_fields
            fields, _ = get_merged_fields(group[0])

        if not fields:
            for ent in group:
                fill_log.append({
                    "entity_name": ent.get("name", ""), "ont_type": ont_type,
                    "filled_fields": [], "status": "无字段模板，跳过",
                })
                type_counts[ont_type] = type_counts.get(ont_type, 0) + 1
            continue

        prompt = build_fill_values_prompt(ont_type, fields)
        entity_names_list = [e.get("name", "") for e in group]
        entity_list_text = "\n".join(f"- {n}" for n in entity_names_list)

        try:
            response = await llm.ainvoke([
                HumanMessage(content=prompt),
                HumanMessage(
                    content=f"请为以下实体填写字段值（类型={type_name}, ont_type={ont_type}）：\n{entity_list_text}\n返回 JSON："
                ),
            ])
            text = response.content if hasattr(response, "content") else str(response)
            result = parse_entities_json(text)

            if result.pop("_parse_error", None):
                for ent in group:
                    fill_log.append({
                        "entity_name": ent.get("name", ""), "ont_type": ont_type,
                        "filled_fields": [], "status": "LLM JSON 解析失败",
                    })
                    type_counts[ont_type] = type_counts.get(ont_type, 0) + 1
                continue

            for filled_ent in result.get("entities", []):
                nm = (filled_ent.get("name") or "").strip()
                target = next((e for e in group if e.get("name", "").strip() == nm), None)
                if not target:
                    continue

                existing_props = target.get("_existing_props") or {}
                new_props = filled_ent.get("properties") or {}
                is_existing = target.get("_graph_status") == GRAPH_STATUS_EXISTING

                current_props = target.setdefault("properties", {})

                filled_fields: list[str] = []
                for code in fields:
                    llm_val = new_props.get(code)
                    if not llm_val:
                        continue

                    if is_existing:
                        existing_val = field_value(existing_props, code) if code.startswith("ontoL_") else existing_props.get(code)
                        if not existing_val:
                            current_props[code] = llm_val
                            filled_fields.append(code)
                    else:
                        if code not in current_props or not current_props.get(code):
                            current_props[code] = llm_val
                            filled_fields.append(code)

                filled_count += len(filled_fields)
                key_attrs = {"ontoL_precondition", "ontoL_execution", "ontoL_cost", "ontoL_constraint"}
                key_filled = [f for f in filled_fields if f in key_attrs]
                detail = f"共 {len(filled_fields)} 个: {filled_fields[:8]}"
                if key_filled:
                    detail = f"🎯关键: {key_filled} | " + detail

                fill_log.append({
                    "entity_name": nm, "ont_type": ont_type,
                    "filled_fields": filled_fields,
                    "key_attrs_filled": key_filled,
                    "status": "ok" if filled_fields else "无新增字段",
                    "graph_status": target.get("_graph_status", GRAPH_STATUS_NEW),
                })
                type_counts[ont_type] = type_counts.get(ont_type, 0) + 1

        except Exception as e:
            for ent in group:
                fill_log.append({
                    "entity_name": ent.get("name", ""), "ont_type": ont_type,
                    "filled_fields": [], "status": f"LLM 调用失败: {e}",
                })
                type_counts[ont_type] = type_counts.get(ont_type, 0) + 1

    # 清理 LLM 填写的无意义值
    _meaningless = {None, "", " ", "-", "/", "null", "None", "—", "——", "无", "N/A", "n/a", "NA"}
    for ent in entities:
        props = ent.get("properties") or {}
        existing_keys = set((ent.get("_existing_props") or {}).keys())
        dirty = []
        for k, v in list(props.items()):
            if k in existing_keys:
                continue
            if not v and v != 0 and v != 0.0:
                dirty.append(k)
            elif isinstance(v, str) and v.strip() in _meaningless:
                dirty.append(k)
        for k in dirty:
            del props[k]
        ent.pop("_field_template", None)

    # ── 业务模板生成 ──
    domain_result = await _generate_domain_templates(entities, model, llm)

    return {
        "entities": entities,
        "filled_count": filled_count,
        "type_counts": type_counts,
        "fill_log": fill_log,
        "domain_templates": domain_result.get("domain_templates", []),
        "domain_log": domain_result.get("domain_log", []),
    }


# ═══════════════════════════════════════════════════════════════════════════
# 业务模板生成
# ═══════════════════════════════════════════════════════════════════════════

async def _generate_domain_templates(
    entities: list[dict], model: str, llm
) -> dict[str, Any]:
    """从已填属性的实体中抽象业务模板和字段，写入 ontol_domain_model。

    流程:
      1. 按 domain_type 分组实体
      2. 构建实体摘要（name + 已填属性的 key-value 样本）
      3. LLM 抽象模板 + 字段
      4. 调用 business.domain_model 写入
      5. 去重：已有模板 code → 更新字段；新模板 code → 创建

    Returns:
        {domain_templates: [...], domain_log: [...]}
    """
    from business.upload.parser import parse_entities_json
    from business.upload.prompts import build_domain_template_prompt
    from langchain_core.messages import HumanMessage

    domain_log: list[dict] = []
    domain_templates: list[dict] = []

    # 按 domain_type 分组
    by_domain: dict[str, list[dict]] = {}
    for ent in entities:
        dt = (ent.get("domain_type") or "").strip()
        if not dt:
            continue
        by_domain.setdefault(dt, []).append(ent)

    if not by_domain:
        return {"domain_templates": [], "domain_log": []}

    # 构建实体摘要
    summary_lines = []
    for dt, group in by_domain.items():
        summary_lines.append(f"\n## domain_type: {dt}")
        for ent in group:
            nm = ent.get("name", "")
            ot = ent.get("ont_type", "")
            props = ent.get("properties", {})
            # 取非空的属性作为样本
            sample = {k: v for k, v in list(props.items())[:20] if v and str(v).strip()}
            summary_lines.append(f"- {nm} (ont_type={ot})")
            for k, v in sample.items():
                val_str = str(v)[:80]
                summary_lines.append(f"    {k}: {val_str}")
    summary = "\n".join(summary_lines)

    try:
        prompt = build_domain_template_prompt()
        response = await llm.ainvoke([
            HumanMessage(content=prompt),
            HumanMessage(
                content=f"以下是从文档中识别并填写好属性的实体，请从中抽象业务模板和字段：\n{summary}\n返回 JSON："
            ),
        ])
        text = response.content if hasattr(response, "content") else str(response)
        result = parse_entities_json(text)

        if result.pop("_parse_error", None):
            domain_log.append({
                "status": "error", "action": "业务模板生成",
                "detail": "LLM JSON 解析失败",
            })
            return {"domain_templates": [], "domain_log": domain_log}

        # 写入 ontol_domain_model
        from business.domain_model import (
            create_domain, get_domain_by_code,
            create_domain_field, list_domain_field_codes,
            upsert_domain,
        )

        for tmpl in result.get("domain_templates", []):
            tmpl_name = tmpl.get("name", "")
            tmpl_code = tmpl.get("code", "")
            if not tmpl_name or not tmpl_code:
                continue

            # 查重：code 已存在？
            existing = get_domain_by_code(tmpl_code)
            if existing:
                domain_id = existing["id"]
                action = "更新"
                domain_log.append({
                    "status": "matched", "action": "业务模板",
                    "detail": f"模板「{tmpl_name}」(code={tmpl_code}) 已存在",
                })
            else:
                domain_id = create_domain({
                    "name": tmpl_name,
                    "code": tmpl_code,
                    "domain_parent_relation_type": "R_SUBCLASS_OF",
                    "domain_description": tmpl.get("domain_description", ""),
                    "domain_synonym": tmpl.get("domain_synonym", ""),
                    "domain_level": 0,
                })
                action = "创建"
                domain_log.append({
                    "status": "created", "action": "业务模板",
                    "detail": f"模板「{tmpl_name}」(code={tmpl_code}) 已创建",
                })

            # 该模板下已有字段的 code 集合
            existing_codes = list_domain_field_codes(domain_id)

            # 写字段
            field_count = 0
            for fld in tmpl.get("fields", []):
                fld_code = fld.get("code", "")
                if not fld_code:
                    continue
                if fld_code in existing_codes:
                    continue  # 已有字段不重复创建

                try:
                    create_domain_field(domain_id, {
                        "name": fld.get("name", fld_code),
                        "code": fld_code,
                        "data_type": fld.get("data_type", "VARCHAR"),
                        "length": fld.get("length", ""),
                        "required": fld.get("required", "0"),
                        "default": fld.get("default", ""),
                        "desc": fld.get("attr_desc", fld.get("desc", "")),
                        "order": fld.get("order", 0),
                    })
                    field_count += 1
                except Exception as e:
                    logger.warning(f"创建领域字段失败 ({fld_code}): {e}")

            if field_count:
                domain_log.append({
                    "status": "fields_added", "action": "字段新增",
                    "detail": f"模板「{tmpl_name}」新增 {field_count} 个字段",
                })

            domain_templates.append({
                "domain_id": domain_id,
                "name": tmpl_name,
                "code": tmpl_code,
                "action": action,
                "fields_count": len(tmpl.get("fields", [])),
            })

    except Exception as e:
        domain_log.append({
            "status": "error", "action": "业务模板生成",
            "detail": f"LLM 调用失败: {e}",
        })

    return {"domain_templates": domain_templates, "domain_log": domain_log}
