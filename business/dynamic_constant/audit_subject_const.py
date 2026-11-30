"""
审核主体编码常量
================
统一入口，全系统唯一，前后端一致。5 种编码描述审核执行主体。

编码规则：
    00 = MANUAL         人工审核 — 由人工进行内容判断，准确率高但成本高、速度慢
    01 = AUTOMATIC      自动审核 — 由算法/规则引擎自动判定，速度快但可能误杀
    02 = HYBRID         人机协同审核 — 机器预审 + 人工复核，兼顾效率与准确性
    03 = CROWDSOURCED   众包审核 — 外包给第三方众包平台或兼职人员处理
    04 = EXPERT         专家审核 — 由领域专家进行专业内容判定（如医疗、法律）

使用方式：
    from business.dynamic_constant.audit_subject_const import (
        AUDIT_SUBJECT_CODES, AUDIT_SUBJECT_LABEL_CN, AUDIT_SUBJECT_DEFAULT,
        AUDIT_SUBJECT_MANUAL, AUDIT_SUBJECT_AUTOMATIC, AUDIT_SUBJECT_HYBRID,
        AUDIT_SUBJECT_CROWDSOURCED, AUDIT_SUBJECT_EXPERT,
    )
"""

# ══════════════════════════════════════════════════════════
# 审核主体编码常量
# ══════════════════════════════════════════════════════════

AUDIT_SUBJECT_MANUAL: str       = "00"  # 人工审核 — 由人工进行内容判断，准确率高但成本高、速度慢
AUDIT_SUBJECT_AUTOMATIC: str    = "01"  # 自动审核 — 由算法/规则引擎自动判定，速度快但可能误杀
AUDIT_SUBJECT_HYBRID: str       = "02"  # 人机协同审核 — 机器预审 + 人工复核，兼顾效率与准确性
AUDIT_SUBJECT_CROWDSOURCED: str = "03"  # 众包审核 — 外包给第三方众包平台或兼职人员处理
AUDIT_SUBJECT_EXPERT: str       = "04"  # 专家审核 — 由领域专家进行专业内容判定（如医疗、法律）

# 默认值（新建审核记录时的默认审核主体）
AUDIT_SUBJECT_DEFAULT: str = AUDIT_SUBJECT_MANUAL

# ══════════════════════════════════════════════════════════
# 编码 → 中文标签
# ══════════════════════════════════════════════════════════

AUDIT_SUBJECT_LABEL_CN: dict[str, str] = {
    AUDIT_SUBJECT_MANUAL:       "人工审核",
    AUDIT_SUBJECT_AUTOMATIC:    "自动审核",
    AUDIT_SUBJECT_HYBRID:       "人机协同审核",
    AUDIT_SUBJECT_CROWDSOURCED: "众包审核",
    AUDIT_SUBJECT_EXPERT:       "专家审核",
}

# 全部合法编码集合（用于校验）
AUDIT_SUBJECT_CODES: frozenset = frozenset(AUDIT_SUBJECT_LABEL_CN.keys())
