"""
推理日志语义模板
---------------
impact_oneself / impacted_by 的统一语义生成函数。

语义模板：
  impact_oneself = 由于{行为}，原因是{msg}，导致了{结果}
  impacted_by    = 由于受到了{name}的{行为}影响，结果是{msg}，导致了{结果}

────────────────────────────────────────────────────
impact_oneself（自身行为）场景：
────────────────────────────────────────────────────
  源节点 precondition 通过   → 由于自检，原因是{precondition_msg}，通过
  源节点 precondition 阻断   → 由于自检，原因是{precondition_msg}，被阻断
  源节点 execution          → 由于执行，原因是{execution_msg}，成立
  目标节点 precondition 通过 → 由于自检，原因是{precondition_msg}，通过
  目标节点 precondition 阻断 → 由于自检，原因是{precondition_msg}，被阻断
  目标节点 execution        → 由于执行，原因是{execution_msg}，成立

────────────────────────────────────────────────────
impacted_by（受谁影响）场景：
────────────────────────────────────────────────────
  受上游自检影响(通过)  → 由于受到了{源name}的自检影响，结果是{precondition_msg}，通过
  受上游自检影响(阻断)  → 由于受到了{源name}的自检影响，结果是{precondition_msg}，被阻断
  受上游执行影响        → 由于受到了{源name}的执行影响，结果是{execution_msg}，成立
  级联阻断下游          → 由于受到了{阻断源name}的阻断影响，结果是{阻断源name}阻断，被级联阻断
  边 condition 不通过   → 由于边condition不通过，结果是condition不成立，被阻断

写入规范（P7 强制）：
  先 _addImpact() 写内存，后 _flushImpactFields() 统一刷 DB。
  禁止分步直接 update_node_props 写 impact 字段。阻断时覆盖而非追加。

所有 step2_reason.py 中写入 impact 字段时必须走本模块函数，禁止硬编码字符串。
"""


def impactOneself(action: str, msg: str, result: str) -> str:
    """生成 impact_oneself 字段内容。

    模板：由于{行为}，原因是{msg}，导致了{结果}

    Args:
        action: 行为名称 — "自检" / "执行"
        msg:    原因消息 — precondition_msg / execution_msg
        result: 结果     — "通过" / "被阻断" / "成立" / "未成立"
    """
    # 消息截取
    short_msg = str(msg or "")[:200]
    return f"由于{action}，原因是{short_msg}，导致了{result}"


def impactedBy(sourceName: str, action: str, msg: str, result: str) -> str:
    """生成 impacted_by 字段内容。

    模板：由于受到了{name}的{行为}影响，结果是{msg}，导致了{结果}

    Args:
        sourceName: 源节点名称
        action:     源节点的行为 — "自检" / "执行" / "阻断"
        msg:        结果消息 — precondition_msg / execution_msg
        result:     导致的结果 — "通过" / "被阻断" / "被级联阻断" / "成立"
    """
    short_msg = str(msg or "")[:200]
    parts = [f"由于受到了{sourceName}的{action}影响"]
    if short_msg:
        parts.append(f"结果是{short_msg}")
    parts.append(f"导致了{result}")
    return "，".join(parts)


def impactedByEdgeBlock() -> str:
    """边 condition 不通过时的 impacted_by。"""
    return "由于边condition不通过，结果是condition不成立，被阻断"


def impactedByCascade(blockerName: str) -> str:
    """级联阻断下游节点时的 impacted_by。"""
    return f"由于受到了{blockerName}的阻断影响，结果是{blockerName}阻断，被级联阻断"


def impactedByExternal(sourceName: str, action: str, msg: str) -> str:
    """外部节点被引用时的 impacted_by（外部节点不在调用方内存中，直接刷 DB）。"""
    short_msg = str(msg or "")[:200]
    return f"由于受到了{sourceName}的{action}影响，结果是{short_msg}"
