"""
推理引擎公用模块
----------------
· ReasoningEvent — 所有推理引擎共享的 SSE 事件类型
· _init_inference — 推理前清空副本空间推理字段（全链路 / 固定链 共用）

具体实现见：
  · forward_target_chain_reason/ — 三步流水线 + 寻路引擎（shortestPath / weightedPath / fullChainPath）
"""

from dataclasses import dataclass, field

from common.utils.logger import get_logger
from business.dynamic_constant.copy_data_status_const import INFERENCE_STATE_DEFAULT, INFERENCE_STATE_BLOCKED

logger = get_logger(__name__)


# ═══════════════════════════════════════════════════════════════════
# 推理事件 — 所有引擎 YY 的 SSE 事件类型
# ═══════════════════════════════════════════════════════════════════

@dataclass
class ReasoningEvent:
    """SSE 流式推送的推理事件。"""

    step: int        # 当前步骤编号（0=校验, 1=克隆/建边/继承, 2=逐节点推理）
    event: str       # 事件类型："step_start" | "log" | "step_end" | "node_done" | "done" | "error"
    message: str     # 人类可读的中文日志消息（展示在推理控制台）
    data: dict = field(default_factory=dict)  # 附加结构化数据（节点 ID、计数等）


# ═══════════════════════════════════════════════════════════════════
# _init_inference — 全链路 / 固定链 共用
# ═══════════════════════════════════════════════════════════════════

async def _init_inference(copy_version: str) -> int:
    """推理初始化：清空副本所有节点/边的推理状态和 DSL 执行结果。

    每次重新推理前调用，确保从干净起点开始。返回重置的节点数。"""
    from business.reasoning.forward_reason.graph_ops import get_driver as _gd

    try:
        driver = await _gd()
        async with driver.session() as session:
            # 非 M_EXCEPTION 节点 → 重置为待推理(00)
            result = await session.run(
                "MATCH (n) WHERE n.copy_version = $cv AND (n.ont_type IS NULL OR n.ont_type <> 'M_EXCEPTION') "
                "SET n.copy_state = $ist, n.ontoL_copy_state = $ist, n.ontoL_impacted_by = '', n.ontoL_impact_oneself = '', n.rule_impact = '', n.ontoL_precondition_val = '', "
                "n.ontoL_precondition_msg = '', n.ontoL_execution_val = '', n.ontoL_execution_msg = '' "
                "RETURN count(n) AS cnt",
                cv=copy_version, ist=INFERENCE_STATE_DEFAULT)
            rec = await result.single()
            cnt = rec["cnt"] if rec else 0
            # M_EXCEPTION 节点 → 保持阻断(04)
            await session.run(
                "MATCH (n) WHERE n.copy_version = $cv AND n.ont_type = 'M_EXCEPTION' "
                "SET n.copy_state = $blk, n.ontoL_copy_state = $blk, n.ontoL_impacted_by = '', n.ontoL_impact_oneself = '', n.rule_impact = '', n.ontoL_precondition_val = '', "
                "n.ontoL_precondition_msg = '', n.ontoL_execution_val = '', n.ontoL_execution_msg = ''",
                cv=copy_version, blk=INFERENCE_STATE_BLOCKED)
            # 边重置
            await session.run(
                "MATCH ()-[e]->() WHERE e.copy_version = $cv "
                "SET e.copy_state = $ist, e.ontoL_copy_state = $ist, e.ontoL_impacted_by = '', e.ontoL_condition_val = '', e.ontoL_condition_msg = '', e.ontoL_execution_val = '', e.ontoL_execution_msg = ''",
                cv=copy_version, ist=INFERENCE_STATE_DEFAULT)
            logger.info("_init_inference: done", copy_version=copy_version, reset_count=cnt)
            return cnt
    except Exception as e:
        logger.warning("_init_inference: failed (non-blocking)", copy_version=copy_version, error=str(e))
        return 0


__all__ = ["ReasoningEvent", "_init_inference"]
