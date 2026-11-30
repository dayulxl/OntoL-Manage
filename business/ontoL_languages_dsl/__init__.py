"""
OntoL_languages_dsl — 图数据库 DSL 语言翻译器
=============================================
解析 DSL 语法 → 编译为 Cypher → 在 Memgraph 上执行。

与推理机的职责边界：
  DSL — 独立的语言翻译器。接收 DSL 字符串，产出查询/操作结果。只做解析语法 + 执行 Cypher。
  推理机 — 只负责调用 DSL 并拿结果，不碰语言内部逻辑。

用法:
    import business.ontoL_languages_dsl as gp

    # 节点查询
    gp.n("Person").filter('[age>18]').attr("*").limit(10)

    # 边查询
    gp.e("*").attr("*").limit(10)
    gp.e("R_CONTAINS").filter('[confidence>0.8]').attr("*")
"""

from .core.builder import Builder
from .core.context import Context
from .lang_classifier import DSLResult  # noqa: F401
from .syntax_validator import (  # noqa: F401
    validate as validateSyntax,
    validateMany as validateManySyntax,
    ValidationResult,
    ValidationError,
)
from .exceptions import (
    OntoLLanguagesDslError, ParseError, CompileError, ExecutionError,
    ConnectionError, QueryTimeoutError,
    InvalidSelectorError, AmbiguousTargetError,
)


# ── 两个入口实例 ──
_n = Builder(kind="node")
_e = Builder(kind="edge")


class _Graph:
    """模块级代理: __call__ 默认走节点查询, .n=节点, .e=边。"""

    n: Builder = _n
    e: Builder = _e

    def __call__(self, *args, **kwargs):
        return self.n(*args, **kwargs)

    def __repr__(self):
        return "OntoL_languages_dsl($n=node, $e=edge)"


# 不替换 sys.modules，保持子包 import 畅通。
import sys as _sys
_graph = _Graph()

# 暴露异常类和核心类型到模块
_graph.OntoLLanguagesDslError = OntoLLanguagesDslError
_graph.ParseError = ParseError
_graph.CompileError = CompileError
_graph.ExecutionError = ExecutionError
_graph.ConnectionError = ConnectionError
_graph.QueryTimeoutError = QueryTimeoutError
_graph.InvalidSelectorError = InvalidSelectorError
_graph.AmbiguousTargetError = AmbiguousTargetError
_graph.Context = Context
_graph.Builder = Builder

# 模块属性注入
_this = _sys.modules[__name__]
for _k, _v in vars(_graph).items():
    if not _k.startswith('_'):
        setattr(_this, _k, _v)
_this.__class__ = type(
    'OntoModule', (type(_this),),
    {'__call__': lambda self, *a, **kw: _graph(*a, **kw)}
)
