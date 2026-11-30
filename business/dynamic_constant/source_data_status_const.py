"""
数据原始状态编码常量
==================
操控原始数据的生命周期状态。作用域: ontol_cope_config.cope_version_status (SQLite) + 原始数据操作。

编码规则：
    00 = 待处理          — 副本刚创建/数据待处理
    01 = 处理中          — 数据处理正在进行中
    02 = 已处理          — 数据处理完成
    03 = 已删除          — 副本已软删除/数据已删除
    04 = 失败       — 创建原始数据失败
    06 = 待触发          — 推理已完成，等待触发下游行为
    07 = 触发中          — 触发行为正在执行中
    08 = 已触发          — 触发行为已执行完毕
    09 = 触发失败        — 触发行为执行失败
    10 = 禁用/不合法     — 公理推理不合法，跟 precondition 无关

使用方式：
    from business.dynamic_constant.source_data_status_const import (
        STATUS_DEFAULT, STATUS_LABEL_CN, STATUS_CODES,
        STATUS_PENDING, STATUS_RUNNING, STATUS_DONE, STATUS_DELETED, STATUS_BLOCKED,
        STATUS_TRIGGER_FAILED,
        STATUS_DISABLED,
        # 兼容旧名
        COPE_STATUS_DEFAULT, INFERENCE_STATE_DEFAULT,
        INFERENCE_STATE_PENDING, INFERENCE_STATE_DONE, INFERENCE_STATE_BLOCKED,
    )
"""

# ══════════════════════════════════════════════════════════
# 统一编码常量（全系统唯一）
# ══════════════════════════════════════════════════════════

STATUS_PENDING: str    = "00"  # 待处理       | 待推理
STATUS_RUNNING: str    = "01"  # 处理中
STATUS_DONE: str       = "02"  # 已处理
STATUS_DELETED: str    = "03"  # 已删除
STATUS_BLOCKED: str    = "04"  # 失败

STATUS_READY_TRIGGER: str  = "06"  # 待触发 — 推理已完成，等待触发其他行文
STATUS_TRIGGERING: str     = "07"  # 触发中 — 触发行为正在执行中
STATUS_TRIGGERED: str      = "08"  # 已触发 — 触发行为已执行完毕
STATUS_TRIGGER_FAILED: str = "09"  # 触发失败 — 触发行为执行失败
STATUS_DISABLED: str       = "10"  # 禁用/不合法 — 公理推理不合法（如继承关系等），跟 precondition 无关

# 默认值（新建副本 / 副本节点克隆时均用此值）
STATUS_DEFAULT: str = STATUS_PENDING

# ══════════════════════════════════════════════════════════
# 编码 → 中文标签（统一）
# 不同场景含义不同，以各常量上方注释为准
# ══════════════════════════════════════════════════════════

STATUS_LABEL_CN: dict[str, str] = {
    STATUS_PENDING:       "待处理",
    STATUS_RUNNING:       "处理中",
    STATUS_DONE:          "已处理",
    STATUS_DELETED:       "已删除",
    STATUS_BLOCKED:       "阻断/停止",
    STATUS_READY_TRIGGER: "待触发",
    STATUS_TRIGGERING:    "触发中",
    STATUS_TRIGGERED:     "已触发",
    STATUS_TRIGGER_FAILED: "触发失败",
    STATUS_DISABLED:      "禁用/不合法",
}

# 全部合法编码集合（用于校验）
STATUS_CODES: frozenset = frozenset(STATUS_LABEL_CN.keys())

# ══════════════════════════════════════════════════════════
# 兼容旧引用别名（指向统一常量，保证存量代码不改也能跑）
# ══════════════════════════════════════════════════════════

# cope_version_status 旧别名
COPE_STATUS_DEFAULT: str     = STATUS_DEFAULT       # "00"
COPE_STATUS_LABEL_CN: dict   = STATUS_LABEL_CN
COPE_STATUS_CODES: frozenset = STATUS_CODES

# inference_state 旧别名 — 值已从旧编码(01/02/03)迁移到统一编码(00/02/04)
INFERENCE_STATE_PENDING: str  = STATUS_PENDING       # "00" (旧值 "01"→新值 "00")
INFERENCE_STATE_DONE: str     = STATUS_DONE          # "02" (旧值 "02"→新值 "02"，不变)
INFERENCE_STATE_BLOCKED: str  = STATUS_BLOCKED       # "04" (旧值 "03"→新值 "04")
INFERENCE_STATE_DEFAULT: str  = STATUS_DEFAULT       # "00"
INFERENCE_STATE_LABEL_CN: dict   = STATUS_LABEL_CN
INFERENCE_STATE_CODES: frozenset = STATUS_CODES

