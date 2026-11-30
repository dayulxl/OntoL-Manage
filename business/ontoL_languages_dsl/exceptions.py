"""
自定义异常
==========
OntoL_languages_dsl DSL 专用异常体系。
"""


class OntoLLanguagesDslError(Exception):
    """OntoL_languages_dsl 基类异常。"""
    pass


class ParseError(OntoLLanguagesDslError):
    """选择器语法解析错误。"""

    def __init__(self, selector: str, reason: str = ""):
        self.selector = selector
        self.reason = reason
        msg = f"Failed to parse selector: '{selector}'"
        if reason:
            msg += f" — {reason}"
        super().__init__(msg)


class CompileError(OntoLLanguagesDslError):
    """AST 编译为 Cypher 时失败。"""

    def __init__(self, message: str, node=None):
        self.node = node
        super().__init__(message)


class ExecutionError(OntoLLanguagesDslError):
    """Cypher 数据库执行失败。"""

    def __init__(self, cypher: str, message: str):
        self.cypher = cypher
        super().__init__(f"Query execution failed: {message}\nCypher: {cypher}")


class ConnectionError(OntoLLanguagesDslError):
    """图数据库连接失败。"""
    pass


class QueryTimeoutError(OntoLLanguagesDslError):
    """查询超时。"""
    pass


class InvalidSelectorError(OntoLLanguagesDslError):
    """非法选择器。"""

    def __init__(self, selector: str):
        super().__init__(f"Invalid selector: '{selector}'")


class AmbiguousTargetError(OntoLLanguagesDslError):
    """属性操作目标不唯一（对多个对象做属性读写）。"""

    def __init__(self, prop: str):
        super().__init__(
            f"Cannot access property '{prop}' on multiple objects. "
            f"Use a specific selector like $(\"#ID\") or filter to a single node."
        )
