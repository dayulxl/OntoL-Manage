"""
固定边链推理机
-------------
四步流程 + 重新克隆 + 全流程推演。

模块：
  · step0_find_path  — 寻路：最短路径 / 权重最优路径 / 下游遍历
  · step1_check      — 检查数据公理：种子节点前置校验
  · step2_clone      — 复制克隆：克隆路径上的节点（含祖先）+ 继承 + 建副本边
  · step3_reason     — 推理返回：按路径边顺序逐边推理

入口：
  · clear_cope_nodes        — 清理副本节点
  · reclone_by_cope_mode    — 重新克隆（寻路→检查→克隆，不推演）
  · re_infer_cope           — 再次推理（不寻路/不检查/不克隆，直接推理）
  · walk_edge_chain_by_mode — 全流程推演（寻路→检查→克隆→推理）
  · ChainReasoningEngine.walk_edge_chain(path_nodes, path_edges, ...) — SSE yield

与主推理机的区别：
  · 克隆 → 只克隆路径上的节点+祖先，不 BFS 下游 5 层
  · 推理 → 按路径边顺序遍历，不 BFS 展开所有出边
"""

from business.reasoning.forward_reason.forward_target_chain_reason.step0_find_path import filterPath, filterPathByLambda
from business.reasoning.forward_reason.forward_target_chain_reason.engine_sandbox_wargame import (
    ChainReasoningEngine,
    build_path_from_edge_chain,
    clear_cope_nodes,
    reclone_by_cope_mode,
    re_infer_cope,
    walk_edge_chain_by_mode,
)
from business.reasoning.forward_reason.forward_target_chain_reason.engine_api_chat import filter_engine
from business.reasoning.forward_reason.forward_target_chain_reason.step1_check import chain_step0_check
from business.reasoning.forward_reason.forward_target_chain_reason.step2_clone import chain_clone_and_relink
from business.reasoning.forward_reason.forward_target_chain_reason.step3_reason import chain_step2_reason
from business.reasoning.forward_reason.forward_target_chain_reason.special_onto_handler import (
    SpecialOntoHandler,
    DefaultHandler,
    ExceptionHandler,
    SpecialOntoRegistry,
)

__all__ = [
    "PathFinder",
    "filterPath",
    "ChainReasoningEngine",
    "build_path_from_edge_chain",
    "clear_cope_nodes",
    "reclone_by_cope_mode",
    "re_infer_cope",
    "walk_edge_chain_by_mode",
    "filter_engine",
    "chain_step0_check",
    "chain_clone_and_relink",
    "chain_step2_reason",
    # 特殊本体类型处理器
    "SpecialOntoHandler",
    "DefaultHandler",
    "ExceptionHandler",
    "SpecialOntoRegistry",
]
