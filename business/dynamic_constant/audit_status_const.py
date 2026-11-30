"""
审核状态编码常量
================
统一入口，全系统唯一，前后端一致。5 种编码覆盖审核完整生命周期。

编码规则：
    00 = PENDING    待审核（初始状态）
    01 = APPROVED   已通过
    02 = REJECTED   已驳回/拒绝
    03 = WITHDRAWN  已撤回（用户主动撤回）
    04 = CANCELLED  已取消/作废

使用方式：
    from business.dynamic_constant.audit_status_const import (
        AUDIT_STATUS_CODES, AUDIT_STATUS_LABEL_CN, AUDIT_STATUS_DEFAULT,
        AUDIT_STATUS_PENDING, AUDIT_STATUS_APPROVED, AUDIT_STATUS_REJECTED,
        AUDIT_STATUS_WITHDRAWN, AUDIT_STATUS_CANCELLED,
    )
"""

# ══════════════════════════════════════════════════════════
# 审核状态编码常量
# ══════════════════════════════════════════════════════════

AUDIT_STATUS_PENDING: str   = "00"  # 待审核（初始状态）
AUDIT_STATUS_APPROVED: str  = "01"  # 已通过
AUDIT_STATUS_REJECTED: str  = "02"  # 已驳回/拒绝
AUDIT_STATUS_WITHDRAWN: str = "03"  # 已撤回（用户主动撤回）
AUDIT_STATUS_CANCELLED: str = "04"  # 已取消/作废

# 默认值（新建审核记录时的初始状态）
AUDIT_STATUS_DEFAULT: str = AUDIT_STATUS_PENDING

# ══════════════════════════════════════════════════════════
# 编码 → 中文标签
# ══════════════════════════════════════════════════════════

AUDIT_STATUS_LABEL_CN: dict[str, str] = {
    AUDIT_STATUS_PENDING:   "待审核",
    AUDIT_STATUS_APPROVED:  "已通过",
    AUDIT_STATUS_REJECTED:  "已驳回",
    AUDIT_STATUS_WITHDRAWN: "已撤回",
    AUDIT_STATUS_CANCELLED: "已取消",
}

# 全部合法编码集合（用于校验）
AUDIT_STATUS_CODES: frozenset = frozenset(AUDIT_STATUS_LABEL_CN.keys())

# ══════════════════════════════════════════════════════════
# 终态集合 — 到达这些状态后不可再流转
# ══════════════════════════════════════════════════════════

# 可流转状态（只有待审核可以流转到其他状态）
AUDIT_STATUS_TRANSITION_SOURCE: frozenset = frozenset({AUDIT_STATUS_PENDING})

# 终态（不可再变更）
AUDIT_STATUS_FINAL: frozenset = frozenset({
    AUDIT_STATUS_APPROVED,
    AUDIT_STATUS_REJECTED,
    AUDIT_STATUS_WITHDRAWN,
    AUDIT_STATUS_CANCELLED,
})
