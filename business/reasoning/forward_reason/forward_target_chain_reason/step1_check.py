"""
固定链 Step 1 — 公理校验（继承冲突）
-----------------------------------
对所有路径节点执行公理合法性校验：
继承链上的父节点不能有互斥属性冲突。
"""

from typing import Optional

from business.reasoning.forward_reason.engine import ReasoningEvent
from business.reasoning.forward_reason.graph_ops import get_node, climb_relationship_chain, merge_inherited_props


async def chain_step0_check(
    seed_sf: int,
    copy_version: str = "",
) -> Optional[ReasoningEvent]:
    """检查种子节点的公理合法性（继承冲突）。

    校验内容: 种子节点继承链上的父节点不能有互斥属性冲突。
    """
    orig_node = await get_node(seed_sf)
    if orig_node is None:
        return ReasoningEvent(step=1, event="error",
            message=f"⛔ Step 1 校验阻断 — 原始节点 sf={seed_sf} 不存在")

    orig_props = orig_node.get("props", {}) or {}
    name = orig_props.get("name") or orig_props.get("code") or str(seed_sf)

    # 继承冲突校验：查父节点，不能有互斥属性
    rel_type = orig_props.get("relationship", "").strip()
    if rel_type:
        ancestor_levels = await climb_relationship_chain(seed_sf, rel_type)
        if ancestor_levels:
            _, has_conflict = merge_inherited_props(ancestor_levels, orig_node)
            if has_conflict:
                return ReasoningEvent(step=1, event="step_end",
                    message=f"⛔ Step 1 校验阻断 — 节点「{name}」继承链父节点属性互斥冲突")

    return None
