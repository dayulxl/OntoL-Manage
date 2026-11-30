"""
固定链 Step 2 — 复制克隆
------------------------
以边为中心：收集所有边的唯一端点 → 克隆节点 → 克隆边。
确保所有边和节点在副本空间就绪，供 Step 3 推理使用。
"""

from typing import AsyncIterator, Optional

from business.reasoning.forward_reason.engine import ReasoningEvent
from business.reasoning.forward_reason.graph_ops import (
    clone_node, get_clone_snowflake_id_by_source_id,
    clone_edge, get_edge_by_snowflake_id, update_node_props,
    parse_multi_instance, _query_dynamic_source,
    clone_node_multi, clone_node_replicate, get_node,
)


async def chain_clone_and_relink(
    path_nodes: list[dict],
    path_edges: list[dict],
    copy_version: str,
    parent_step: int = 2,
    init_node_props: Optional[dict] = None,
) -> AsyncIterator[ReasoningEvent]:
    """以边为中心克隆：收集所有边的唯一端点 → 克隆节点（支持多实例）→ 逐边克隆（一一对应）。

    多实例：节点 db_dynamic_source 配置 multi_instance.multi=true 时，查询返回 N 行 → 克隆 N 个副本（一行一个）。
    follow=true 时，下游节点同比例复制（复制上游实例数，级联传播）。

    Args:
        path_nodes: Step 0 返回的节点列表
        path_edges: Step 0 返回的边列表
        copy_version: 副本版本号
        parent_step: 日志用步编号
        init_node_props: 初始节点（种子节点）属性覆盖 dict（属性名→属性值）。克隆后动态覆盖到种子副本节点，无值的属性不覆盖

    Yields:
        ReasoningEvent — 日志 + 结束时 data 含 edge_chain/seed_sf
    """
    if not path_edges:
        yield ReasoningEvent(step=parent_step, event="error", message="path_edges 为空，无边可克隆")
        return

    seed_sf = path_nodes[0].get("snowflake_id") if path_nodes else None

    yield ReasoningEvent(step=parent_step, event="log",
        message=f"  以边为中心克隆 — {len(path_edges)} 条边 | 种子 sf={seed_sf}")

    # ── 1. 收集所有唯一端点 + 边信息（按边 snowflake_id 去重）──
    endpoint_sfs: set[int] = set()
    edges: list[tuple] = []  # (source_sf, target_sf, rel_type, rel_props, edge_sf)
    seen_edge_sfs: set[int] = set()
    for edge_info in path_edges:
        orig_edge_sf = edge_info.get("snowflake_id")
        if orig_edge_sf is None or orig_edge_sf in seen_edge_sfs: continue
        orig_edge = await get_edge_by_snowflake_id(orig_edge_sf)
        if orig_edge is None: continue
        seen_edge_sfs.add(orig_edge_sf)
        endpoint_sfs.add(orig_edge["source_sf"])
        endpoint_sfs.add(orig_edge["target_sf"])
        edges.append((orig_edge["source_sf"], orig_edge["target_sf"],
                      orig_edge["rel_type"], orig_edge.get("rel_props", {}), orig_edge_sf))

    # ── 2. 确定每个节点的实例数（multi）+ follow 标记 ──
    inst_count: dict[int, int] = {}
    follow_flags: dict[int, bool] = {}
    multi_flags: dict[int, bool] = {}
    multi_results: dict[int, tuple[list, dict]] = {}
    for nsf in endpoint_sfs:
        node = await get_node(nsf)
        props = node.get("props", {}) if node else {}
        multi, follow = parse_multi_instance(props)
        multi_flags[nsf] = multi
        follow_flags[nsf] = follow
        inst_count[nsf] = 1
        if multi:
            # 种子运行时属性在克隆后才落库，查询延后到 Step 3。
            if nsf == seed_sf and init_node_props:
                multi_flags[nsf] = False
                continue
            try:
                result = await _query_dynamic_source(props)
            except Exception as exc:
                multi_flags[nsf] = False
                yield ReasoningEvent(step=parent_step, event="log",
                    message=f"  节点 {nsf} 动态数据预查询失败，推迟到推理阶段: {str(exc)[:200]}")
                continue
            if result and result[0]:
                multi_results[nsf] = result
                inst_count[nsf] = len(result[0])
            else:
                multi_flags[nsf] = False

    # ── 3. follow 级联：迭代传播实例数到下游（直到稳定）──
    changed = True
    while changed:
        changed = False
        for (src_sf, tgt_sf, _rel, _rp, _esf) in edges:
            if follow_flags.get(src_sf, False) and inst_count.get(src_sf, 1) > 1:
                if inst_count.get(tgt_sf, 1) != inst_count[src_sf]:
                    inst_count[tgt_sf] = inst_count[src_sf]
                    changed = True

    # ── 4. 克隆所有节点（按实例数）──
    copy_sfs: dict[int, list[int]] = {}
    clone_count = 0
    for nsf in endpoint_sfs:
        count = inst_count.get(nsf, 1)
        if multi_flags.get(nsf, False):
            copy_sfs[nsf] = await clone_node_multi(nsf, copy_version, multi_results[nsf])
        elif count > 1:
            # follow 级联下游：复制 count 份（数据相同，都是原始节点克隆）
            copy_sfs[nsf] = await clone_node_replicate(nsf, copy_version, count)
        else:
            existing = await get_clone_snowflake_id_by_source_id(copy_version, nsf)
            if existing is not None:
                copy_sfs[nsf] = [existing]
            else:
                copy_sfs[nsf] = [await clone_node(nsf, copy_version)]
        clone_count += len(copy_sfs[nsf])

    # ── 5. 覆盖初始节点属性（种子第一实例，动态赋值，无值不赋）──
    if init_node_props and seed_sf is not None and seed_sf in copy_sfs and copy_sfs[seed_sf]:
        seed_copy_sf = copy_sfs[seed_sf][0]
        # update_node_props 内部过滤 None 值 — 无值/None 的属性不覆盖
        await update_node_props(seed_copy_sf, init_node_props)

    # ── 6. 逐边克隆（一一对应：src[i] → tgt[i]）──
    edge_count = 0
    for (src_sf, tgt_sf, rel_type, rel_props, edge_sf) in edges:
        src_list = copy_sfs.get(src_sf, [])
        tgt_list = copy_sfs.get(tgt_sf, [])
        # 一一对应建边：实例数取两端最小值
        n = min(len(src_list), len(tgt_list))
        for i in range(n):
            await clone_edge(src_list[i], tgt_list[i], rel_type, rel_props,
                             source_id=edge_sf, copy_version=copy_version)
            edge_count += 1

    # 提取边 snowflake_id 列表，供 Step 3 推理使用
    edge_chain = [e.get("snowflake_id") for e in path_edges if e.get("snowflake_id") is not None]

    yield ReasoningEvent(step=parent_step, event="log",
        message=f"  克隆完成 — {clone_count} 个新节点, {edge_count} 条边")
    yield ReasoningEvent(step=parent_step, event="step_end",
        message=f"Step 2 完成 — 克隆 {clone_count} 个节点, 建边 {edge_count} 条",
        data={"clone_count": clone_count, "edge_count": edge_count,
              "edge_chain": edge_chain, "seed_sf": seed_sf})
