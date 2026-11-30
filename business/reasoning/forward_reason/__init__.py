"""
图推理机业务域 — 公共 API
------------------------

所有调用方直接导入 forward_target_chain_reason 模块使用 walk_edge_chain_by_mode。

    from business.reasoning.forward_reason.forward_target_chain_reason import walk_edge_chain_by_mode
"""

from business.reasoning.forward_reason.engine import ReasoningEvent
from business.reasoning.forward_reason.rules import Rule, RuleRegistry, RuleVerdict, ValidationLevel
from business.reasoning.forward_reason.rules import (
    check_precondition, propagate_confidence, DEFAULT_RULE,
)


async def forward_target_chain_reason(
    copy_version: str,
    edge_chain: list[int],
    confidence_threshold: float = 0.5,
    rules: list[str] | None = None,
    init_node_props: dict | None = None,
) -> dict:
    """固定边链推理 — 同步收集式内部 API。

    Args:
        copy_version: 副本版本号（必填）
        edge_chain: 边 snowflake_id 列表，按顺序逐边推理。种子 = 第一条边的源节点
        confidence_threshold: 置信度阈值 (0.01~1.0)
        rules: 启用的规则名称列表
        init_node_props: 初始节点属性覆盖 dict，克隆后动态覆盖到种子副本节点，无值不赋

    Returns:
        {copy_version, log, edge_cards, error}
    """
    if not edge_chain:
        return {"copy_version": "", "log": [], "edge_cards": [], "error": "edge_chain 为空"}

    from business.reasoning.forward_reason.forward_target_chain_reason import (
        ChainReasoningEngine,
        build_path_from_edge_chain,
    )

    # Step 0: edge_chain → path_nodes + path_edges
    path_nodes, path_edges = await build_path_from_edge_chain(edge_chain)
    if not path_nodes:
        return {"copy_version": "", "log": [], "edge_cards": [], "error": "无法从 edge_chain 构建路径节点"}

    eng = ChainReasoningEngine(
        registry=RuleRegistry.with_defaults(),
        confidence_threshold=confidence_threshold,
    )
    result = {"copy_version": "", "log": [], "edge_cards": [], "error": None}
    try:
        async for event in eng.walk_edge_chain(
            path_nodes=path_nodes,
            path_edges=path_edges,
            copy_version=copy_version,
            rules=rules,
            init_node_props=init_node_props,
        ):
            result["log"].append(event.message)
            if event.event == "done":
                result["copy_version"] = eng.copy_version
            elif event.event == "edge_card":
                result["edge_cards"].append(event.data)
            elif event.event == "error":
                result["error"] = event.message
    except Exception as e:
        result["error"] = str(e)

    return result
