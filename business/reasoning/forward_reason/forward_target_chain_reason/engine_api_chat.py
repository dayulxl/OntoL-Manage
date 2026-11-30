"""filter_engine — Chat Agent 专用：过滤 → 推理。Step 0 只调 filterPath。"""

from typing import AsyncIterator, Optional

from common.utils.logger import get_logger
from business.reasoning.forward_reason.engine import ReasoningEvent

logger = get_logger(__name__)


async def filter_engine(
    pathResult: dict,
    # filterPath 固定条件
    nodeName: str = "",
    nodeProps: Optional[dict] = None,
    edgeType: str = "",
    edgeProps: Optional[dict] = None,
    # filterPath Lambda 条件
    nodeFns: Optional[list] = None,
    edgeFns: Optional[list] = None,
    keepOrphanNodes: bool = False,
    # filterPath 路径优选
    pickMode: str = "",
    # 推理参数
    confidence_threshold: float = 0.5,
    copy_version: str = "",
    init_node_props: Optional[dict] = None,
) -> AsyncIterator[ReasoningEvent]:
    """api_chat 专用：过滤 → 检查公理 → 克隆 → 推理。副本内部生成，大模型不感知。

    init_node_props: 初始节点属性覆盖 dict，克隆后动态覆盖到种子副本节点，无值不赋。
    """
    from business.reasoning.forward_reason.forward_target_chain_reason.step0_find_path import filterPath as _filterPath
    from business.reasoning.forward_reason.forward_target_chain_reason.step1_check import chain_step0_check
    from business.reasoning.forward_reason.forward_target_chain_reason.step2_clone import chain_clone_and_relink
    from business.reasoning.forward_reason.forward_target_chain_reason.step3_reason import chain_step2_reason

    from business.tool.uuid_gen import new_id
    copy_version = copy_version or new_id()

    # ── Step 0: 过滤 ──
    yield ReasoningEvent(step=0, event="step_start", message="═══ Step 0: 过滤")
    before = f"{len(pathResult.get('nodes',[]))}节点 {len(pathResult.get('edges',[]))}边"
    pathResult = await _filterPath(
        pathResult,
        nodeName=nodeName or None, nodeProps=nodeProps or None,
        edgeType=edgeType or None, edgeProps=edgeProps or None,
        nodeFns=nodeFns, edgeFns=edgeFns,
        keepOrphanNodes=keepOrphanNodes, pickMode=pickMode,
    )
    yield ReasoningEvent(step=0, event="log",
        message=f"  🔍 {before} → {len(pathResult.get('nodes',[]))}节点 {len(pathResult.get('edges',[]))}边")

    path_nodes = pathResult.get("nodes", [])
    path_edges = pathResult.get("edges", [])
    if not path_nodes:
        yield ReasoningEvent(step=0, event="error", message="过滤后无节点，推理终止"); return

    # ── Step 1: 检查数据公理（所有路径节点）──
    seed_sf = path_nodes[0].get("snowflake_id") if path_nodes else 0
    yield ReasoningEvent(step=1, event="step_start", message=f"═══ Step 1: 检查数据公理 | 种子 sf={seed_sf}")
    block_event = await chain_step0_check(seed_sf, copy_version)
    if block_event is not None:
        block_event.step = 1; yield block_event
        yield ReasoningEvent(step=1, event="done", message="═══ 推理停止 — Step 1 公理校验阻断",
            data={"copy_version": copy_version, "blocked": True})
        return
    yield ReasoningEvent(step=1, event="log", message=f"  ✅ Step 1 公理校验通过")

    # ── 清理旧副本节点（每次推理前清空，重新克隆）──
    from business.reasoning.forward_reason.forward_target_chain_reason.engine_sandbox_wargame import clear_cope_nodes
    deleted = await clear_cope_nodes(copy_version)
    if deleted > 0:
        yield ReasoningEvent(step=2, event="log",
            message=f"  🧹 清理旧副本节点 — {deleted} 个节点已删除")

    # ── Step 2: 复制克隆 ──
    yield ReasoningEvent(step=2, event="step_start",
        message=f"═══ Step 2: 复制克隆 | {len(path_nodes)} 节点 + {len(path_edges)} 边 → 副本 {copy_version}")
    clone_count = 0; edge_count = 0
    async for ev in chain_clone_and_relink(path_nodes, path_edges, copy_version, parent_step=2, init_node_props=init_node_props):
        yield ev
        if ev.event == "step_end" and ev.data:
            clone_count = ev.data.get("clone_count", 0); edge_count = ev.data.get("edge_count", 0)

    from business.reasoning.forward_reason.graph_ops import get_clone_by_source_id
    copy_seed_node = await get_clone_by_source_id(copy_version, seed_sf)
    if copy_seed_node is None:
        yield ReasoningEvent(step=2, event="error",
            message=f"❌ Step 2 失败 — 克隆后无法定位种子副本节点 (source_id={seed_sf})")
        return
    step3_copy_sf = copy_seed_node["props"].get("snowflake_id")
    yield ReasoningEvent(step=2, event="step_end",
        message=f"Step 2 完成 — 克隆 {clone_count} 节点, 建边 {edge_count} 条",
        data={"step3_copy_sf": step3_copy_sf, "copy_version": copy_version})

    # ── Step 3: 推理返回 ──
    edge_chain = [e.get("snowflake_id") for e in path_edges if e.get("snowflake_id") is not None]
    from business.reasoning.forward_reason.engine import _init_inference
    reset_count = await _init_inference(copy_version)
    if reset_count > 0:
        yield ReasoningEvent(step=3, event="log", message=f"  🔄 推理初始化完成 → {reset_count} 个节点已重置")

    yield ReasoningEvent(step=3, event="step_start",
        message=f"═══ Step 3: 推理返回 | 起点 copy_sf={step3_copy_sf} | {len(edge_chain)} 条边")
    try:
        async for event in chain_step2_reason(
            step3_copy_sf, copy_version, confidence_threshold, edge_chain, reuse_precloned=True):
            yield event
    except Exception as e:
        logger.error("filter_engine_step3_error", extra={"error": str(e)})
        yield ReasoningEvent(step=3, event="error", message=f"边链推理异常: {e}")
        raise

    yield ReasoningEvent(step=0, event="done",
        message=f"═══ 过滤推演完成 | {clone_count} 节点, {edge_count} 边",
        data={"copy_version": copy_version, "clone_count": clone_count, "edge_count": edge_count})
