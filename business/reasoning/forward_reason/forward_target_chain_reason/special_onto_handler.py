"""
特殊本体类型执行逻辑
====================
当推理机对节点执行 execution DSL 时，先查 SpecialOntoRegistry：如果该节点
ont_type 注册了专用 handler，则调用 handler.execute() 替代默认 DSL 执行。

每种特殊本体类型只需继承 SpecialOntoHandler + 覆写 execute()，再注册到 Registry 即可。

使用示例:
    class ApiOntoHandler(SpecialOntoHandler):
        ont_type = "M_API_ONTO"
        desc = "自定义接口 — execution 时发起 HTTP 调用"

        async def execute(self, expr, nodeSf, nodeProps, copyVersion):
            # 发起 HTTP 请求，不跑 DSL
            result = await httpClient.post(nodeProps["url"], ...)
            return ExecuteResult(val=True, msg=f"HTTP {result.status}")

    SpecialOntoRegistry.register(ApiOntoHandler())
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ═══════════════════════════════════════════════════════════════
# 执行结果 — 与 DSLResult 对齐
# ═══════════════════════════════════════════════════════════════

@dataclass
class ExecuteResult:
    """特殊本体 handler 的执行返回值，与 DSL 层的 DSLResult 对齐。"""
    val: bool = False
    """执行结果：True=成功/成立，False=失败/不成立。"""
    msg: str = ""
    """执行描述消息（人类可读）。"""


# ═══════════════════════════════════════════════════════════════
# 基类 — 默认跑 DSL
# ═══════════════════════════════════════════════════════════════

class SpecialOntoHandler:
    """特殊本体类型处理器基类。

    子类只需覆盖两个东西:
        ont_type: str   — 本体类型编码
        execute()       — 自定义执行逻辑

    默认行为 (DefaultHandler): 跑普通 DSL，跟没注册一样。
    """

    ont_type: str = ""
    """本体类型编码（如 M_EXCEPTION、M_API_ONTO）。空字符串 = 不匹配任何类型。"""

    desc: str = "默认处理器 — 跑普通 DSL"
    """处理器说明。"""

    async def execute(
        self, expr: str, nodeSf: int, nodeProps: dict, copyVersion: str,
    ) -> ExecuteResult:
        """执行节点的 execution DSL（或自定义逻辑）。

        Args:
            expr: 节点 execution 字段的字符串值（DSL 表达式或自定义格式）
            nodeSf: 当前副本节点的 snowflake_id
            nodeProps: 当前副本节点的全部属性 dict
            copyVersion: 副本版本号

        Returns:
            ExecuteResult — val=True 表示执行成功，msg 为说明文字。
        """
        # 默认：跑 DSL
        return await _runDsl(expr, nodeSf, nodeProps, copyVersion)


# ═══════════════════════════════════════════════════════════════
# 内置处理器
# ═══════════════════════════════════════════════════════════════

class DefaultHandler(SpecialOntoHandler):
    """默认处理器 — 普通本体，跑 DSL。"""
    ont_type = "__default__"
    desc = "默认处理器（跑普通 DSL）"


class ExceptionHandler(SpecialOntoHandler):
    """M_EXCEPTION 异常本体处理器。

    M_EXCEPTION 初始状态为阻断(04)，不参与常规推理。
    execution 字段存的是异常补偿逻辑，待上游事件触发后执行。
    """
    ont_type = "M_EXCEPTION"
    desc = "异常本体 — 导入默认阻断，待上游事件触发后执行补偿逻辑"


# ═══════════════════════════════════════════════════════════════
# 注册表
# ═══════════════════════════════════════════════════════════════

class SpecialOntoRegistry:
    """特殊本体处理器注册表（类级单例）。

    使用:
        handler = SpecialOntoRegistry.get(nodeProps.get("ont_type"))
        result = await handler.execute(expr, nodeSf, nodeProps, copyVersion)
    """

    _handlers: dict[str, SpecialOntoHandler] = {}
    _default: SpecialOntoHandler = DefaultHandler()
    _builtins: list[SpecialOntoHandler] = [ExceptionHandler()]

    @classmethod
    def _ensureBuiltins(cls):
        """确保内置处理器已注册（幂等）。"""
        if not cls._handlers:
            for h in cls._builtins:
                cls._handlers[h.ont_type] = h

    @classmethod
    def register(cls, handler: SpecialOntoHandler):
        """注册一个处理器。同 ont_type 后注册的覆盖先注册的。"""
        if not handler.ont_type:
            raise ValueError(f"handler.ont_type 不能为空: {handler}")
        cls._ensureBuiltins()
        cls._handlers[handler.ont_type] = handler

    @classmethod
    def get(cls, ontType: str | None) -> SpecialOntoHandler:
        """按 ont_type 获取处理器。找不到返回 DefaultHandler。"""
        cls._ensureBuiltins()
        if not ontType:
            return cls._default
        return cls._handlers.get(ontType, cls._default)

    @classmethod
    def has(cls, ontType: str | None) -> bool:
        """是否有注册的非默认处理器。"""
        cls._ensureBuiltins()
        return ontType is not None and ontType in cls._handlers


# ═══════════════════════════════════════════════════════════════
# 内置：默认 DSL 执行（handler.execute() 兜底用）
# ═══════════════════════════════════════════════════════════════

async def _runDsl(expr: str, nodeSf: int, nodeProps: dict, copyVersion: str) -> ExecuteResult:
    """跑 DSL 表达式（与 step3_reason._execWithRetry 等效）。"""
    from business.ontoL_languages_dsl.lang_classifier import DSLResult

    try:
        from business.reasoning.forward_reason.forward_target_chain_reason.step3_reason import _cloneMissingNodes, _exec
        await _cloneMissingNodes(expr, copyVersion)
    except Exception as e:
        return ExecuteResult(val=False, msg=f"DSL_ERR: clone_missing: {e}")

    try:
        r: DSLResult = await _exec(expr, "", nodeSf, nodeProps, copyVersion)
        return ExecuteResult(val=bool(r.val), msg=r.msg)
    except Exception as e:
        return ExecuteResult(val=False, msg=f"DSL_ERR: {e}")
