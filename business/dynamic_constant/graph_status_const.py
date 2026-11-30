"""
图节点/边导入状态常量
====================
全系统唯一入口，定义自动导入管线中实体在图中的命中状态。

编码规则：
    "new"      — 图中无此节点/边，可安全新增
    "existing" — 图中有且 ont_type 一致，按已有属性合并（LLM 只补空字段，不覆盖已有值）
    "conflict" — 图中有但 ont_type 不一致，立即写入 ontol_audit_log，不参与后续步骤

使用方式：
    from business.dynamic_constant.graph_status_const import (
        GRAPH_STATUS_LABEL_CN, GRAPH_STATUS_CODES,
        GRAPH_STATUS_NEW, GRAPH_STATUS_EXISTING, GRAPH_STATUS_CONFLICT,
    )
"""

# ══════════════════════════════════════════════════════════
# 统一编码常量（全系统唯一）
# ══════════════════════════════════════════════════════════

GRAPH_STATUS_NEW: str      = "new"       # 图中无 → 可安全新增
GRAPH_STATUS_EXISTING: str = "existing"  # 图中有且 ont_type 一致 → 按已有值合并修改
GRAPH_STATUS_CONFLICT: str = "conflict"  # 图中有但 ont_type 不一致 → 写入 audit_log，阻断

# 默认值（新节点默认状态）
GRAPH_STATUS_DEFAULT: str = GRAPH_STATUS_NEW

# ══════════════════════════════════════════════════════════
# 编码 → 中文标签
# ══════════════════════════════════════════════════════════

GRAPH_STATUS_LABEL_CN: dict[str, str] = {
    GRAPH_STATUS_NEW:      "新增",
    GRAPH_STATUS_EXISTING: "已有（修改）",
    GRAPH_STATUS_CONFLICT: "冲突（需审批）",
}

# 全部合法编码集合（用于校验）
GRAPH_STATUS_CODES: frozenset = frozenset(GRAPH_STATUS_LABEL_CN.keys())
