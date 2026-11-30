"""本体治理领域的公共入口。

外部模块（路由层、推理机）只能通过本模块引用治理能力，禁止直接导入
governance_service 子模块 —— 模块内部交互接口统一在此管理。
"""

from business.governance.governance_service import (
    GovernanceError,
    GovernanceNotFoundError,
    append_inference_proof,
    create_release,
    create_rule,
    evaluate_release_quality,
    finish_inference_run,
    get_impact_report,
    get_inference_proof,
    get_release,
    graph_quality_gate,
    graph_quality_gate_for_snapshot,
    list_inference_runs,
    list_releases,
    list_rules,
    model_quality_gate,
    publish_release,
    start_inference_run,
    test_rule,
    transition_release,
    transition_rule,
)

__all__ = [
    # 异常
    "GovernanceError", "GovernanceNotFoundError",
    # 发布版本
    "create_release", "list_releases", "get_release", "transition_release", "publish_release",
    # 质量门禁
    "model_quality_gate", "graph_quality_gate", "graph_quality_gate_for_snapshot", "evaluate_release_quality",
    # 治理规则
    "create_rule", "list_rules", "test_rule", "transition_rule",
    # 影响分析
    "get_impact_report",
    # 推理证据
    "start_inference_run", "append_inference_proof", "finish_inference_run",
    "list_inference_runs", "get_inference_proof",
]
