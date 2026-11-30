"""实体字段值补全 — LLM 根据字段模板填写缺失值，尽量使用7种符号语言。

[FEAT] 补全前先查 Memgraph：
  - 已有节点 → 标记 _graph_status=GRAPH_STATUS_EXISTING + _existing_node_id，LLM 只补空字段，不覆盖已有值
  - 新节点   → 标记 _graph_status=GRAPH_STATUS_NEW，LLM 按模板全量填写
  - 已有边   → 标记 _edge_status='existing'，不会重复创建
"""
from __future__ import annotations

import asyncio

from business.dynamic_constant.graph_status_const import GRAPH_STATUS_NEW, GRAPH_STATUS_EXISTING
from business.ontology import load_ontology_types, get_inherited_fields, load_domain_types, get_domain_inherited_fields


# ═══════════════════════════════════════════════════════════════════════════════
# 图数据库查询 — 已有节点/边
# ═══════════════════════════════════════════════════════════════════════════════

async def _query_existing_graph_data(entity_names: list[str], rel_pairs: list[tuple] | None = None) -> dict:
    """[FEAT] 查询 Memgraph 中已存在的节点和边。

    Args:
        entity_names: 实体名称列表，用于 MATCH (n) WHERE n.name IN $names
        rel_pairs: 关系三元组列表 [(subj, pred, obj), ...]，空则跳过边查询

    Returns:
        {
            "nodes": {name: {snowflake_id, labels, props}},
            "edges": {(subj, pred, obj): {props}},
        }
    """
    existing: dict[str, dict] = {"nodes": {}, "edges": {}}
    if not entity_names:
        return existing

    from business.reasoning.forward_reason.graph_ops import search_nodes_by_names, search_edges_by_names

    # ── 查已有节点 ──
    existing["nodes"] = await search_nodes_by_names(entity_names)

    # ── 查已有边 ──
    if rel_pairs:
        existing["edges"] = await search_edges_by_names(entity_names)

    return existing


# ═══════════════════════════════════════════════════════════════════════════════
# 属性差异对比
# ═══════════════════════════════════════════════════════════════════════════════

def _diff_props(parsed_props: dict, existing_props: dict) -> dict:
    """比较解析属性与图中已有属性，返回差异结构。

    Returns:
        {
            "new_fields": {key: value},            # 解析有、已有无
            "changed_fields": {key: [old, new]},   # 两边都有但值不同
            "unchanged_count": int,                 # 两边相同的字段数
            "has_changes": bool,
        }
    """
    parsed_keys = set(parsed_props.keys())
    existing_keys = set(existing_props.keys())

    new_fields: dict = {}
    changed_fields: dict = {}
    unchanged_count = 0

    for k in parsed_keys & existing_keys:
        pv = parsed_props.get(k)
        ev = existing_props.get(k)
        if pv == ev or (not pv and not ev):
            unchanged_count += 1
        else:
            changed_fields[k] = [ev, pv]

    for k in parsed_keys - existing_keys:
        v = parsed_props.get(k)
        if v:  # 有值才算新增，空值忽略
            new_fields[k] = v

    # 已有有但解析无的不算变更（MERGE 不会删除字段）—— 忽略

    has_changes = bool(new_fields or changed_fields)

    return {
        "new_fields": new_fields,
        "changed_fields": changed_fields,
        "unchanged_count": unchanged_count,
        "has_changes": has_changes,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# 获取实体的合并字段模板 — 大模型管道
# ═══════════════════════════════════════════════════════════════════════════════

# @作用: 大模型管道 (/upload Step1+Step2) — 合并 ontol_model(继承链) + domain(级联) 全量字段模板
# LLM 需要看到所有字段才能完整提取和补全值，和UI配置页的单表单查不同
# ontol_model 和 ontol_domain_model 独立互补：分别按 ont_type + domain 查各自字段，合并返回
def get_merged_fields(entity: dict) -> dict:
    """获取单个实体的完整字段模板（ontol_model继承链 + domain级联 合集）。

    Args:
        entity: {"name": str, "ont_type": str, "domain_type": str, "domain_code": str}

    Returns:
        (merged_fields, domain_id_or_None)
        合并后的字段 dict {code: field_info}，domain 字段覆盖同 code 本体字段
    """
    from business.ontology.template_service import resolve_domain_for_ont_type

    ont_type = (entity.get("ont_type") or "").strip()
    if not ont_type:
        return {}, None

    # 本体字段：直接按 ont_type 查继承链
    ont_fields = get_inherited_fields(ont_type) if ont_type else {}

    # 业务实例模板字段：按 domain_code/domain_type 匹配
    domain_type = (entity.get("domain_type") or "").strip()
    domain_code = (entity.get("domain_code") or "").strip()
    domain_id: str | None = None
    domain_fields = {}
    if domain_code or domain_type:
        try:
            domain_id = resolve_domain_for_ont_type(ont_type, domain_type, domain_code)
            domain_fields = get_domain_inherited_fields(domain_id)
        except ValueError:
            domain_fields = {}

    # domain 字段覆盖同名本体字段
    return {**ont_fields, **domain_fields}, domain_id


# ═══════════════════════════════════════════════════════════════════════════════
# 主入口 — LLM 字段值补全（含图数据查重）
# ═══════════════════════════════════════════════════════════════════════════════

async def _fill_type_group(llm, ont_type: str, group: list[dict], fields: dict) -> dict:
    """[并行] 对一组同类型实体调用 LLM 填写字段值。

    由 fill_entity_values 按 ont_type 分组后并发调度，各组之间无依赖。
    不写共享状态，只返回本组独立统计，由调用方汇总合并。

    Args:
        llm: LangChain LLM 实例
        ont_type: 本体类型
        group: 该类型的实体列表（原地修改，填值写回 target["properties"]）
        fields: 该类型的合并字段模板

    Returns:
        {filled_count, type_counts, fill_log} — 本组的独立统计
    """
    from business.upload.prompts import build_fill_values_prompt
    from business.upload.parser import parse_entities_json
    from langchain_core.messages import HumanMessage

    group_filled_count = 0                          # 本组补全的字段总数
    group_type_counts: dict[str, int] = {ont_type: 0}  # 本组实体计数
    group_fill_log: list[dict] = []                 # 本组填写日志

    pollute = build_fill_values_prompt(ont_type, fields)
    entity_names_list = [e.get("name", "") for e in group]
    entity_list_text = "\n".join(f"- {n}" for n in entity_names_list)

    try:
        response = await llm.ainvoke([
            HumanMessage(content=pollute),
            HumanMessage(content=f"请为以下实体填写字段值（类型={ont_type}）：\n{entity_list_text}\n返回 JSON："),
        ])
        text = response.content if hasattr(response, "content") else str(response)
        result = parse_entities_json(text)
        if result.pop("_parse_error", None):
            for ent in group:
                group_fill_log.append({
                    "entity_name": ent.get("name", ""), "ont_type": ont_type,
                    "filled_fields": [], "status": "LLM 返回 JSON 解析失败",
                    "graph_status": ent.get("_graph_status", GRAPH_STATUS_NEW),
                })
                group_type_counts[ont_type] = group_type_counts.get(ont_type, 0) + 1
            return {"filled_count": group_filled_count, "type_counts": group_type_counts, "fill_log": group_fill_log}

        for filled_ent in result.get("entities", []):
            nm = (filled_ent.get("name") or "").strip()
            target = next((e for e in group if e.get("name", "").strip() == nm), None)
            if not target:
                continue

            old_props = target.get("properties") or {}
            new_props = filled_ent.get("properties") or {}
            is_existing = target.get("_graph_status") == GRAPH_STATUS_EXISTING

            filled_fields: list[str] = []
            # 遍历字段模板：LLM 填了且图中为空/新节点才写入
            for code in fields:
                if code in new_props and new_props[code]:
                    if is_existing:
                        # [FEAT] 已有节点：只有图中该字段为空时才用 LLM 值
                        current_val = old_props.get(code)
                        if not current_val:
                            old_props[code] = new_props[code]
                            filled_fields.append(code)
                    else:
                        # 新节点：LLM 填了就用
                        if not old_props.get(code):
                            old_props[code] = new_props[code]
                            filled_fields.append(code)

            target["properties"] = old_props
            group_filled_count += len(filled_fields)
            group_fill_log.append({
                "entity_name": nm, "ont_type": ont_type,
                "filled_fields": filled_fields,
                "status": "ok" if filled_fields else "无新增字段",
                "graph_status": target.get("_graph_status", "new"),
            })
            group_type_counts[ont_type] = group_type_counts.get(ont_type, 0) + 1

    except Exception as e:
        for ent in group:
            group_fill_log.append({
                "entity_name": ent.get("name", ""), "ont_type": ont_type,
                "filled_fields": [], "status": f"LLM 调用失败: {str(e)}",
                "graph_status": ent.get("_graph_status", GRAPH_STATUS_NEW),
            })
            group_type_counts[ont_type] = group_type_counts.get(ont_type, 0) + 1

    return {"filled_count": group_filled_count, "type_counts": group_type_counts, "fill_log": group_fill_log}


async def fill_entity_values(entities: list[dict], model: str = "") -> dict:
    """[FEAT] LLM 字段值补全 — 先查 Memgraph 判定新建/更新，再按模板填写。

    Step 0: 查询 Memgraph 已有数据
      - 命中 → _graph_status='existing' + _existing_node_id，已有属性并入 entity.properties（已有值优先）
      - 未命中 → _graph_status='new'

    Step 1: LLM 填写
      - existing 实体：LLM 只填空值字段，不覆盖图中已有值
      - new 实体：LLM 全量填写

    Args:
        entities: Step1 产出的实体列表
        model: LLM 配置 ID

    Returns:
        {entities, filled_count, type_counts, fill_log,
         graph_existing_count, graph_new_count, entity_diffs, summary}
    """
    from business.llm_manage.llm_service import get_llm

    llm = get_llm(model)

    # ═══════════════════════════════════════════════════════════════
    # [FEAT] Step 0: 查 Memgraph 已有节点/边
    # ═══════════════════════════════════════════════════════════════
    entity_names = [e.get("name", "").strip() for e in entities if e.get("name", "").strip()]
    graph_existing_count = 0
    graph_new_count = 0
    entity_diffs: list[dict] = []

    try:
        existing_data = await _query_existing_graph_data(entity_names)
    except Exception:
        # 图数据库不可用时降级：全部按新建处理
        existing_data = {"nodes": {}, "edges": {}}

    existing_nodes = existing_data["nodes"]

    for ent in entities:
        name = (ent.get("name") or "").strip()
        if name in existing_nodes:
            ent["_graph_status"] = GRAPH_STATUS_EXISTING
            ent["_existing_node_id"] = existing_nodes[name]["snowflake_id"]
            graph_existing_count += 1

            # 将图中已有属性合并到 properties（已有值优先，不覆盖）
            existing_props = existing_nodes[name]["props"]
            parsed_props = ent.get("properties") or {}
            ent["_diff"] = _diff_props(parsed_props, existing_props)
            entity_diffs.append({
                "entity_name": name,
                "status": "existing",
                "has_changes": ent["_diff"]["has_changes"],
                "new_fields_count": len(ent["_diff"]["new_fields"]),
                "changed_fields_count": len(ent["_diff"]["changed_fields"]),
            })

            # 合并：已有值优先，解析值只填图中为空的字段
            merged = dict(existing_props)
            for k, v in parsed_props.items():
                existing_val = merged.get(k)
                if existing_val is None or existing_val == "":
                    merged[k] = v if v or v == 0 or v == 0.0 or v is False else ""
            ent["properties"] = merged
        else:
            ent["_graph_status"] = GRAPH_STATUS_NEW
            graph_new_count += 1
            entity_diffs.append({
                "entity_name": name,
                "status": "new",
                "has_changes": True,
                "new_fields_count": 0,
                "changed_fields_count": 0,
            })

    # ═══════════════════════════════════════════════════════════════
    # Step 1: LLM 字段值补全
    # ═══════════════════════════════════════════════════════════════
    filled_count = 0
    type_counts: dict[str, int] = {}
    fill_log: list[dict] = []
    unknown_types: list[dict] = []

    by_type: dict[str, list[dict]] = {}
    for ent in entities:
        ont_type = (ent.get("ont_type") or "M_ENTITY").strip()
        by_type.setdefault(ont_type, []).append(ent)

    # [并行] 按 ont_type 分组并发调用 LLM 填值 — 各组无依赖，串行变并发可省 N-1 次调用耗时
    # 无字段模板的组不调 LLM，同步记录即可；有模板的组并发 gather
    fill_tasks: list = []
    for ont_type, group in by_type.items():
        fields, domain_id = get_merged_fields(group[0])
        if not fields:
            # 无字段模板 → 跳过 LLM 调用
            for ent in group:
                type_counts[ont_type] = type_counts.get(ont_type, 0) + 1
                fill_log.append({
                    "entity_name": ent.get("name", ""), "ont_type": ont_type,
                    "filled_fields": [], "status": "无字段模板，跳过",
                    "graph_status": ent.get("_graph_status", GRAPH_STATUS_NEW),
                })
            unknown_types.append({
                "ont_type": ont_type,
                "entity_names": [e.get("name", "") for e in group],
            })
            continue
        # 有字段模板 → 加入并发任务
        fill_tasks.append(_fill_type_group(llm, ont_type, group, fields))

    # 并发执行所有有模板的组，汇总各组独立统计
    group_results = await asyncio.gather(*fill_tasks)
    for gr in group_results:
        filled_count += gr["filled_count"]
        for t, c in gr["type_counts"].items():
            type_counts[t] = type_counts.get(t, 0) + c
        fill_log.extend(gr["fill_log"])

    # ═══════════════════════════════════════════════════════════════
    # 汇总
    # ═══════════════════════════════════════════════════════════════
    summary_parts = [f"✅ 共补全 {filled_count} 个字段值"]
    if graph_existing_count > 0:
        changed_count = sum(1 for d in entity_diffs if d.get("has_changes"))
        summary_parts.append(
            f"📋 图中已有 {graph_existing_count} 个节点（{changed_count} 个有变更），新增 {graph_new_count} 个"
        )
    if unknown_types:
        unknown_names = ", ".join(t["ont_type"] for t in unknown_types[:5])
        summary_parts.append(f"⚠️ {len(unknown_types)} 个类型无模板: {unknown_names}")

    return {
        "entities": entities,
        "filled_count": filled_count,
        "type_counts": type_counts,
        "fill_log": fill_log,
        "unknown_types": unknown_types,
        # [FEAT] 图数据查重统计
        "graph_existing_count": graph_existing_count,
        "graph_new_count": graph_new_count,
        "entity_diffs": entity_diffs,
        "summary": " | ".join(summary_parts),
    }
