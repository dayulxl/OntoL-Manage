"""
固定边链 Step 3 — 裂变图遍历推理
----------------------------
沿原始边 DFS 递归裂变遍历推理，不 BFS 展开所有出边。

Step 2 已克隆路径节点 + 建副本边（骨架），Step 3 一边推理一边裂变：
节点 precondition → db_dynamic_source 裂变 → execution → 递归下游。
"""

from typing import Any, AsyncIterator

from business.reasoning.forward_reason.engine import ReasoningEvent
from business.ontology import translate_edge_type
from common.exceptions.base import InfrastructureError as GraphQueryError
from business.dynamic_constant.copy_data_status_const import STATUS_DONE, STATUS_BLOCKED
from business.reasoning.forward_reason.graph_ops import (
    get_clone_by_snowflake_id, get_clone_snowflake_id_by_source_id,
    walk_inference_chain_in_copy, update_node_props, update_edge_props,
    get_edge_by_snowflake_id, get_outgoing_inference_edges,
    clone_node, dynamic_replicate_node, api_replicate_node,
)
from business.dynamic_constant.copy_data_status_const import (
    INFERENCE_STATE_BLOCKED,
    INFERENCE_STATE_DONE,
)
from business.reasoning.forward_reason.reasoning_msg_templates import (
    impactOneself,
    impactedByCascade,
)
from business.ontology.system_fields import field_value


# ═══════════════ 工具函数 ═══════════════

async def _exec(expr: str, _lang: str, node_sf: int, copy_props: dict, copy_version: str = "",
                context_type: str = "node", edge_sf: int | None = None):
    from business.ontoL_languages_dsl.lang_classifier import execute, DSLResult
    return await execute(expr, node_sf, copy_props, copy_version, context_type, edge_sf)


def _fmtVal(value) -> str:
    """格式化 DSL 程序返回值，不吞 False/0/空字符串"""
    if value is None: return ""
    if value is True: return "true"
    if value is False: return "false"
    return str(value)


def _truthy(value: Any) -> bool:
    if value is None: return True
    if isinstance(value, bool): return value
    if isinstance(value, str):
        if value.strip().startswith("DSL_ERR:"): return False  # DSL 报错 → 阻断
        return value.strip().lower() != "false"
    return True


def _addImpact(props: dict, field: str, text: str) -> None:
    existing = str(field_value(props, field, "") or "")
    props["ontoL_" + field] = (existing + "; " + text) if existing else text


async def _flushImpactFields(copy_version: str, node_sf: int, memory_props: dict) -> None:
    node = await get_clone_by_snowflake_id(copy_version, node_sf)
    if not node: return
    db_props = node.get("props", {}) or {}
    merged = {}
    for field in ("impact_oneself", "impacted_by"):
        db_val = str(field_value(db_props, field, "") or "")
        mem_val = str(field_value(memory_props, field, "") or "")
        if mem_val and mem_val != db_val:
            merged["ontoL_" + field] = (db_val + "; " + mem_val) if db_val else mem_val
    if merged:
        await update_node_props(node_sf, merged)


async def _cloneMissingNodes(expr: str, copy_version: str) -> int:
    """确保 $n(#ID)/$n('name') 引用的节点在副本空间存在（没有则克隆）。返回克隆数。

    $n(#ID) 可以是副本空间的 snowflake_id，也可以是原始节点的 source_id。
    先按 snowflake_id 查副本空间，没有则按 source_id 查，再没有才尝试克隆。
    """
    import re
    from business.reasoning.forward_reason.graph_ops import search_nodes, get_clone_by_source_id, get_clone_by_snowflake_id

    cloned = 0
    seen: set[str] = set()

    for match in re.finditer(r'\$n\(#(\d+)\)', expr):
        orig_sf_str = match.group(1)
        if orig_sf_str in seen: continue
        seen.add(orig_sf_str)
        node_id = int(orig_sf_str)
        # 先按 snowflake_id 查副本空间（直接命中）
        if await get_clone_by_snowflake_id(copy_version, node_id):
            continue
        # 再按 source_id 查副本空间（已被克隆过）
        if await get_clone_by_source_id(copy_version, node_id):
            continue
        # 没有才克隆（把 node_id 当原始节点 ID），clone 失败不抛
        try:
            await clone_node(node_id, copy_version)
            cloned += 1
        except Exception:
            pass

    for match in re.finditer(r"\$n\(\s*'([^']+)'\s*\)", expr):
        node_name = match.group(1)
        if node_name in seen: continue
        seen.add(node_name)
        results = await search_nodes(node_name, limit=1, copy_version=copy_version)
        if results: continue
        results = await search_nodes(node_name, limit=1, copy_version="")
        if results:
            orig_sf = (results[0].get("props", {}) or {}).get("snowflake_id")
            if orig_sf is not None:
                await clone_node(orig_sf, copy_version)
                cloned += 1
    return cloned


async def _execWithRetry(expr: str, node_sf: int, copy_props: dict, copy_version: str,
                          context_type: str = "node", edge_sf: int | None = None):
    """执行 DSL 表达式。宽容执行：出错不抛异常，标记为不合法继续跑。

    context_type: "node" = $ 是节点, "edge" = $ 是边。
    edge_sf: 当 $ 是边时，边的 snowflake_id（供 next_n() 找目标节点）。

    特殊本体类型走 handler.execute()，不走 DSL。
    """
    from business.ontoL_languages_dsl.lang_classifier import DSLResult
    from business.reasoning.forward_reason.forward_target_chain_reason.special_onto_handler import (
        SpecialOntoRegistry,
    )

    # 特殊本体类型 → 走 handler 自定义执行逻辑
    ont_type = copy_props.get("ont_type", "")
    if SpecialOntoRegistry.has(ont_type):
        handler = SpecialOntoRegistry.get(ont_type)
        import asyncio as _aio
        if _aio.iscoroutinefunction(handler.execute):
            handler_result = await handler.execute(expr, node_sf, copy_props, copy_version)
        else:
            handler_result = handler.execute(expr, node_sf, copy_props, copy_version)
        return DSLResult(val=handler_result.val, msg=handler_result.msg)

    # 默认 → 走 DSL
    try:
        await _cloneMissingNodes(expr, copy_version)
    except Exception as exc:
        return DSLResult(val=False, msg=f"DSL_ERR: clone_missing: {exc}")

    try:
        return await _exec(expr, "", node_sf, copy_props, copy_version, context_type, edge_sf)
    except Exception as exc:
        return DSLResult(val=False, msg=f"DSL_ERR: {exc}")


async def _evaluate_edge(edge_sf: int, node_sf: int, edge_props: dict, copy_version: str) -> tuple[bool, dict]:
    """Run the edge's system DSL fields before visiting its target."""
    props = dict(edge_props)
    condition = field_value(props, "condition")
    if condition is not None and str(condition).strip():
        result = await _execWithRetry(str(condition).strip(), node_sf, props, copy_version, "edge", edge_sf)
        props["ontoL_condition_val"] = _fmtVal(result.val)
        props["ontoL_condition_msg"] = str(result.msg or "")[:1000]
        if not _truthy(result.val):
            await update_edge_props(edge_sf, {
                "ontoL_condition_val": props["ontoL_condition_val"],
                "ontoL_condition_msg": props["ontoL_condition_msg"],
                "copy_state": INFERENCE_STATE_BLOCKED,
            })
            return False, props

    updates = {"copy_state": INFERENCE_STATE_DONE}
    execution = field_value(props, "execution")
    if execution is not None and str(execution).strip():
        result = await _execWithRetry(str(execution).strip(), node_sf, props, copy_version, "edge", edge_sf)
        props["ontoL_execution_val"] = _fmtVal(result.val)
        props["ontoL_execution_msg"] = str(result.msg or "")[:1000]
        updates.update({"ontoL_execution_val": props["ontoL_execution_val"],
                        "ontoL_execution_msg": props["ontoL_execution_msg"]})
    if "ontoL_condition_val" in props:
        updates.update({"ontoL_condition_val": props["ontoL_condition_val"],
                        "ontoL_condition_msg": props["ontoL_condition_msg"]})
    await update_edge_props(edge_sf, updates)
    return True, props


async def _cascade_block(
    copy_version: str, copy_sf: int, memory_props: dict,
) -> int:
    """级联阻断：从当前节点出发，阻断 ds_node_cnt 个下游节点及其出边。
    ds_node_cnt 缺省默认 5。
    """
    ds_node_cnt = 5
    raw_cnt = field_value(memory_props, "ds_node_cnt")
    if raw_cnt is not None:
        try: ds_node_cnt = int(raw_cnt)
        except (ValueError, TypeError): ds_node_cnt = 5

    blocker_name = f"#{copy_sf}"
    blocker_node = await get_clone_by_snowflake_id(copy_version, copy_sf)
    if blocker_node:
        blocker_props = blocker_node.get("props", {}) or {}
        blocker_name = blocker_props.get("name") or f"#{copy_sf}"

    self_pre_msg = str(field_value(memory_props, "precondition_msg", "") or "")[:200]
    self_impact = impactOneself("自检", self_pre_msg, "被阻断")
    memory_props["ontoL_impact_oneself"] = self_impact
    memory_props["ontoL_impacted_by"] = self_impact

    downstream: list[int] = [copy_sf]
    if ds_node_cnt > 0:
        await walk_inference_chain_in_copy(copy_version, copy_sf, downstream, set(), max_depth=ds_node_cnt)

    blocked_count = 0
    for idx, node_sf in enumerate(downstream):
        if idx == 0:
            # 统一刷 DB：copy_state + impact 字段 + precondition 原因
            await update_node_props(node_sf, {
                "copy_state": INFERENCE_STATE_BLOCKED,
                "ontoL_impact_oneself": self_impact,
                "ontoL_impacted_by": self_impact,
                "ontoL_precondition_val": _fmtVal(field_value(memory_props, "precondition_val")),
                "ontoL_precondition_msg": str(field_value(memory_props, "precondition_msg", "")),
            })
        else:
            await update_node_props(node_sf, {
                "copy_state": INFERENCE_STATE_BLOCKED,
                "ontoL_impacted_by": impactedByCascade(blocker_name)})
        try:
            out_edges = await get_outgoing_inference_edges(node_sf)
            for edge in out_edges:
                await update_edge_props(edge["edge_sf"], {"copy_state": INFERENCE_STATE_BLOCKED})
                blocked_count += 1
        except Exception:
            pass

    return len(downstream)


# ═══════════════ 属性提取 ═══════════════

_NODE_KEYS = ["snowflake_id", "name", "ontoL_description", "ontoL_impact_oneself", "ontoL_impacted_by",
              "ontoL_precondition_msg", "ontoL_precondition_val", "ontoL_execution_msg", "ontoL_execution_val",
              "ontoL_copy_state", "copy_version"]
# 副本/查询配置内部字段，不进 edge_card（动态数据源查询出的业务字段要全部进卡片，供大模型读取具体值）
_NODE_INTERNAL_KEYS = {"snowflake_id", "copy_version", "source_id", "copy_state",
                       "ontoL_db_dynamic_source", "ontoL_api_dynamic_source"}


def _node_card(props: dict, **overrides) -> dict:
    c = {key: str(props.get(key) or "") for key in _NODE_KEYS if key not in overrides}
    c["name"] = props.get("name") or props.get("code") or overrides.get("name", "?")
    # 动态数据源查询结果 + 映射的业务字段全部进卡片（排除副本/配置内部字段），让大模型读到具体值
    for key, value in props.items():
        if key not in _NODE_KEYS and key not in _NODE_INTERNAL_KEYS and key != "name":
            c[key] = value
    for key, value in overrides.items(): c[key] = value
    return c


# ═══════════════ 主函数 ═══════════════

async def chain_step2_reason(
    seed_copy_init_snowflake_id: int,
    copy_version: str,
    confidence_threshold: float,
    edge_chain: list[int],
    *,
    reuse_precloned: bool = False,
) -> AsyncIterator[ReasoningEvent]:
    """裂变图遍历推理 — DFS 沿原始边递归，节点裂变后对每个副本动态克隆并递归推演下游。

    Step 2 已单实例克隆所有节点 + 建边（骨架）。Step 3 一边推理一边裂变：
    节点 precondition → db_dynamic_source 裂变 → execution → 递归下游（multi 节点独立克隆，非 multi 共享）。
    """
    from business.reasoning.forward_reason.graph_ops import (
        force_clone_node, parse_multi_instance, get_node, clone_edge, get_clones_by_source_id,
    )
    import sys as _sys

    # 构建原始边邻接表：原始源节点 sf -> 出边 sf 列表
    adj: dict[int, list[int]] = {}
    edge_map: dict[int, dict] = {}
    for edge_sf in edge_chain:
        edge_info = await get_edge_by_snowflake_id(edge_sf)
        if edge_info is None:
            continue
        edge_map[edge_sf] = edge_info
        adj.setdefault(edge_info["source_sf"], []).append(edge_sf)

    seed_node = await get_clone_by_snowflake_id(copy_version, seed_copy_init_snowflake_id)
    seed_orig_sf = seed_node["props"].get("source_id") if seed_node else None

    total_edges = len(edge_chain)
    yield ReasoningEvent(step=2, event="log",
        message=f"链推理开始 — 共 {total_edges} 条边待处理 | 起点 sf={seed_copy_init_snowflake_id}")

    card_count = 0
    visited_non_multi: set[int] = set()  # 非 multi 共享节点去重（只推演一次）

    async def recurse(orig_sf: int, copy_sf: int, depth: int):
        nonlocal card_count
        if depth > 20:
            return
        node = await get_clone_by_snowflake_id(copy_version, copy_sf)
        if node is None:
            return
        props: dict = node.get("props", {}) or {}
        label: str = props.get("name") or props.get("code") or f"sf={copy_sf}"

        # ① precondition（被上游级联阻断 copy_state=04 的节点跳过检查，execution 也不执行）
        precondition_ok = True
        precondition = field_value(props, "precondition")
        is_cascade_blocked = str(props.get("copy_state")).zfill(2) == INFERENCE_STATE_BLOCKED
        if is_cascade_blocked:
            # [FEAT] 已被上游级联阻断 → 跳过 precondition/execution，仅递归下游产"被阻断"边卡片
            precondition_ok = False
        elif precondition is not None and str(precondition).strip():
            precondition_str = str(precondition).strip()
            dsl_result = await _execWithRetry(precondition_str, copy_sf, props, copy_version)
            truthy_val = _truthy(dsl_result.val)
            if not truthy_val:
                # [FIX] precondition 不通过 / DSL 报错 → 统一级联阻断(04)
                precondition_ok = False
                props["ontoL_precondition_val"] = _fmtVal(dsl_result.val)
                props["ontoL_precondition_msg"] = dsl_result.msg[:1000]
                await _cascade_block(copy_version, copy_sf, props)
                # [FEAT] 行为日志：阻断，记录自身影响 impact_oneself + 被影响 impacted_by
                yield ReasoningEvent(step=2, event="log",
                    message=f"📦 {label} 自身影响:{field_value(props, 'impact_oneself', '')} 被影响:{field_value(props, 'impacted_by', '')}")
                card_count += 1
                # DSL 报错 vs 不通过：blocked_by 文案区分（按 msg 前缀判断，val 报错时也是 False）
                if dsl_result.msg and str(dsl_result.msg).startswith("DSL_ERR:"):
                    block_reason = f"源节点「{label}」DSL错误: {dsl_result.msg[:200]}"
                else:
                    block_reason = f"源节点「{label}」precondition 不通过: {dsl_result.msg[:200]}"
                yield ReasoningEvent(step=2, event="edge_card", message=f"edge_card:{label}→⛔",
                    data={"source": _node_card(props, snowflake_id=str(copy_sf), name=label),
                          "relation": {"name": "阻断", "rel_type": "", "ontoL_copy_state": STATUS_BLOCKED},
                          "target": {"name": "—", "snowflake_id": "", "ontoL_copy_state": ""},
                          "status": STATUS_BLOCKED,
                          "blocked_by": block_reason})
                # [FEAT] 阻断不中断：继续递归下游（下游已被级联阻断，recurse 入口 Gate 跳过推演产"被阻断"边卡片）
            else:
                props["ontoL_precondition_val"] = _fmtVal(dsl_result.val)
                props["ontoL_precondition_msg"] = dsl_result.msg[:1000]
                _addImpact(props, "impact_oneself", impactOneself("自检", dsl_result.msg[:200], "通过"))
                # [FEAT] 行为日志：precondition 通过，记录自身影响 impact_oneself
                yield ReasoningEvent(step=2, event="log",
                    message=f"📦 {label} 自身影响:{field_value(props, 'impact_oneself', '')}")

        # ② db_dynamic_source 裂变（multi 节点查询多行 → 动态复制副本）
        copies = [copy_sf]
        db_source_note = ""  # db_dynamic_source 宽容说明（空=正常裂变/无配置）
        if precondition_ok:
            try:
                copies = await dynamic_replicate_node(
                    copy_sf, props, copy_version, reuse_precloned=reuse_precloned)
            except Exception as exc:
                # [FEAT] SQL 报错/未查询到数据 → 宽容：不裂变，保留单节点，仅在 impact_oneself 说明
                copies = [copy_sf]
                if isinstance(exc, GraphQueryError):
                    db_source_note = impactOneself("自检", f"db_dynamic_source 未查询到数据[{label}]", "未裂变")
                else:
                    db_source_note = impactOneself("自检", f"db_dynamic_source SQL报错[{label}]: {str(exc)[:200]}", "未裂变")

            api_copies = []
            for db_copy_sf in copies:
                db_copy_node = await get_clone_by_snowflake_id(copy_version, db_copy_sf)
                db_copy_props = db_copy_node.get("props", {}) if db_copy_node else props
                try:
                    api_copies.extend(await api_replicate_node(db_copy_sf, db_copy_props, copy_version))
                except Exception as exc:
                    api_copies.append(db_copy_sf)
                    db_source_note += impactOneself(
                        "自检", f"api_dynamic_source 接口调用失败[{label}]: {str(exc)[:200]}", "未裂变")
            copies = api_copies

        # ③ 对每个裂变副本：execution + 递归下游
        _, db_follow = parse_multi_instance(props)
        _, api_follow = parse_multi_instance(props, "api_dynamic_source")
        source_follow = db_follow or api_follow
        follow_target_copies: dict[int, list[int]] = {}
        for copy_index, cur_copy_sf in enumerate(copies):
            cur_copy_node = await get_clone_by_snowflake_id(copy_version, cur_copy_sf)
            cur_copy_props: dict = cur_copy_node.get("props", {}) if cur_copy_node else props
            cur_copy_label = cur_copy_props.get("name") or cur_copy_props.get("code") or f"sf={cur_copy_sf}"

            # ③ execution
            if precondition_ok:
                # db_dynamic_source 宽容说明先合并到 impact_oneself（随 execution 统一刷 DB，避免重复）
                if db_source_note:
                    _addImpact(cur_copy_props, "impact_oneself", db_source_note)
                execution_raw = field_value(cur_copy_props, "execution")
                if execution_raw is not None and str(execution_raw).strip():
                    execution_str = str(execution_raw).strip()
                    exec_result = await _execWithRetry(execution_str, cur_copy_sf, cur_copy_props, copy_version)
                    cur_copy_props["ontoL_execution_val"] = _fmtVal(exec_result.val)
                    cur_copy_props["ontoL_execution_msg"] = exec_result.msg[:1000]
                    _addImpact(cur_copy_props, "impact_oneself", impactOneself("执行", exec_result.msg[:200], "成立" if _truthy(exec_result.val) else "未成立"))
                    # [FEAT] 行为日志：execution 执行，记录自身影响 impact_oneself
                    yield ReasoningEvent(step=2, event="log",
                        message=f"📦 {cur_copy_label} 自身影响:{field_value(cur_copy_props, 'impact_oneself', '')}")
                # 刷副本节点 DB + 标记 DONE
                await update_node_props(cur_copy_sf, {"ontoL_precondition_val": field_value(cur_copy_props, "precondition_val", ""),
                                              "ontoL_precondition_msg": field_value(cur_copy_props, "precondition_msg", ""),
                                              "ontoL_execution_val": field_value(cur_copy_props, "execution_val", ""),
                                              "ontoL_execution_msg": field_value(cur_copy_props, "execution_msg", ""),
                                              "copy_state": INFERENCE_STATE_DONE})
                await _flushImpactFields(copy_version, cur_copy_sf, cur_copy_props)

            # 递归下游：沿原始出边
            for edge_sf in adj.get(orig_sf, []):
                edge_info = edge_map[edge_sf]
                tgt_orig_sf = edge_info["target_sf"]
                # 下游副本：上游已裂变（copies>1）时 multi 节点独立克隆，否则复用骨架克隆
                tgt_node = await get_node(tgt_orig_sf)
                tgt_multi = False
                if tgt_node:
                    tgt_multi = (parse_multi_instance(tgt_node["props"])[0]
                                 or parse_multi_instance(tgt_node["props"], "api_dynamic_source")[0])
                if source_follow and len(copies) > 1:
                    if tgt_orig_sf not in follow_target_copies:
                        follow_target_copies[tgt_orig_sf] = await get_clones_by_source_id(copy_version, tgt_orig_sf)
                    target_copies = follow_target_copies[tgt_orig_sf]
                    if copy_index >= len(target_copies):
                        target_copies.append(await force_clone_node(tgt_orig_sf, copy_version))
                    tgt_copy = target_copies[copy_index]
                elif tgt_multi and len(copies) > 1:
                    tgt_copy = await force_clone_node(tgt_orig_sf, copy_version)
                else:
                    tgt_copy = await get_clone_snowflake_id_by_source_id(copy_version, tgt_orig_sf)
                if tgt_copy is None:
                    continue
                # 建副本边（clone_edge 内部幂等，重复建同一边只更新）
                copy_edge_sf = await clone_edge(cur_copy_sf, tgt_copy, edge_info["rel_type"], edge_info.get("rel_props", {}),
                                                source_id=edge_sf, copy_version=copy_version)
                if precondition_ok:
                    edge_ok, edge_props = await _evaluate_edge(
                        copy_edge_sf, cur_copy_sf, edge_info.get("rel_props", {}), copy_version)
                else:
                    edge_ok, edge_props = True, dict(edge_info.get("rel_props", {}))
                    await update_edge_props(copy_edge_sf, {"copy_state": INFERENCE_STATE_BLOCKED})
                if not edge_ok:
                    card_count += 1
                    yield ReasoningEvent(step=2, event="edge_card",
                        message=f"edge_card:{cur_copy_label}→⛔",
                        data={"source": _node_card(cur_copy_props, snowflake_id=str(cur_copy_sf), name=cur_copy_label),
                              "relation": {**edge_props, "name": translate_edge_type(edge_info["rel_type"]),
                                           "rel_type": edge_info["rel_type"], "ontoL_copy_state": STATUS_BLOCKED},
                              "target": {"name": tgt_node["props"].get("name", "") if tgt_node else "",
                                         "snowflake_id": str(tgt_copy)},
                              "status": STATUS_BLOCKED, "blocked_by": edge_props.get("ontoL_condition_msg", "边条件不通过")})
                    continue
                # 非 multi 共享节点：去重，只推演一次
                should_recurse = True
                if not tgt_multi and not (source_follow and len(copies) > 1):
                    if tgt_orig_sf in visited_non_multi:
                        should_recurse = False
                    else:
                        visited_non_multi.add(tgt_orig_sf)
                # 递归目标（目标推演完，状态完整）
                if should_recurse:
                    async for ev in recurse(tgt_orig_sf, tgt_copy, depth + 1):
                        yield ev
                # 递归后读目标状态，产边卡片（target 含完整推演状态）
                tgt_final = await get_clone_by_snowflake_id(copy_version, tgt_copy)
                tgt_final_props = tgt_final.get("props", {}) if tgt_final else {}
                tgt_name = tgt_final_props.get("name") or tgt_final_props.get("code") or f"sf={tgt_orig_sf}"
                # [FEAT] 目标被阻断 → 边卡片 status=BLOCKED（阻断只影响状态，不中断遍历）
                tgt_state = tgt_final_props.get("copy_state")
                edge_status = STATUS_BLOCKED if not precondition_ok or str(tgt_state).zfill(2) == INFERENCE_STATE_BLOCKED else STATUS_DONE
                edge_blocked_by = (f"源节点「{cur_copy_label}」被阻断" if not precondition_ok else
                                   f"目标节点「{tgt_name}」被阻断" if edge_status == STATUS_BLOCKED else "")
                card_count += 1
                yield ReasoningEvent(step=2, event="edge_card",
                    message=f"edge_card:{cur_copy_label}→{tgt_name}",
                    data={"source": _node_card(cur_copy_props, snowflake_id=str(cur_copy_sf), name=cur_copy_label),
                          "relation": {**edge_props, "name": translate_edge_type(edge_info["rel_type"]),
                                       "rel_type": edge_info["rel_type"], "ontoL_copy_state": edge_status},
                          "target": _node_card(tgt_final_props, snowflake_id=str(tgt_copy), name=tgt_name),
                          "status": edge_status, "blocked_by": edge_blocked_by})

    async for ev in recurse(seed_orig_sf, seed_copy_init_snowflake_id, 0):
        yield ev

    print(f"[STEP3] total={total_edges} cards={card_count}", file=_sys.stderr, flush=True)
    yield ReasoningEvent(step=2, event="log",
        message=f"Step 2 完成 — 裂变图遍历推理 ({total_edges} 条原始边)")
