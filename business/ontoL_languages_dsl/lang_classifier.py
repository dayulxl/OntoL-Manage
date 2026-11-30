"""
语言识别与路由层
================
对外统一入口。接收 DSL 字符串 → 识别语言类型 → 路由到对应执行器。

调用方式:
    from business.ontoL_languages_dsl.lang_classifier import execute, DSLResult
    result = await execute(expr, node_id, copy_props, copy_version)
    # result.val     — 计算结果 (bool / int / float / str / list / dict / None)
    # result.msg     — 中文语义描述
    # result.current — 当前对象数据 (节点 props dict / 查询结果列表 / None)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class DSLResult:
    """DSL 表达式执行结果 — 统一返回值结构。

    字段:
        val:     计算结果 (bool / int / float / str / list[dict] / dict / None)
        msg:     中文语义描述 (给大模型看)
        current: 当前对象数据 — 简单表达式/$.引用时为 copy_props，
                 $n查询时为匹配到的节点 props dict 或查询结果列表
    """
    val: Any = False
    msg: str = ""
    current: Any = None


# ── 语言类型常量 ──
LANG = {
    "rdfs:": "rdfs", "owl2:": "owl2", "swrl:": "swrl",
    "sh:": "shacl", "rule:": "rule", "func:": "execution", "cypher:": "cypher",
}


def classify(expr: str) -> str:
    """根据表达式内容判断语言类型。

    返回:
      "dsl_chained"   — 含 $ → 链式 DSL ($n/$e/$r/$)
      "cypher"        — cypher: 前缀
      "execution"          — func: 前缀 / {"execution":...} JSON
      "simple"        — 简单键值比较 (key>N, key=N, hasProperty:key, contains:key,val1,val2,...)
      "rdfs"|"owl2"|"swrl"|"shacl"|"rule" — 符号语言前缀
    """
    s = expr.strip()

    # 含 $ 就是 DSL 链式（语言识别阶段，详细解析在 execute 里）
    if "$" in s:
        return "dsl_chained"

    # 符号语言前缀
    for prefix, lang in LANG.items():
        if s.startswith(prefix):
            return lang

    # func JSON: {"execution":"FUNC_NAME"}
    if s.startswith("{"):
        return "execution"

    # 其余都是简单表达式
    return "simple"


async def execute(expr: str, node_id: int | None, copy_props: dict | None, copy_version: str,
                  context_type: str = "node", edge_sf: int | None = None) -> DSLResult:
    """统一执行入口：AND/OR 拆分委托 core.aggregator → 单原子 classify 路由求值。

    context_type: "node" = $ 是节点, "edge" = $ 是边。
    edge_sf: 当 context_type="edge" 时，边的 snowflake_id。
    """
    from .core import aggregator as _ag

    async def _evalAtom(atom: str) -> DSLResult:
        return await _executeAtom(atom, node_id, copy_props, copy_version,
                                  context_type, edge_sf)

    return await _ag.asyncEvaluate(expr, _evalAtom)


# ── 符号语言 converter 集合 — classify 返回这些 lang 时走统一 converter 路径 ──
_CONVERTER_LANGS = frozenset({"rdfs", "owl2", "swrl", "shacl", "rule"})


async def _executeAtom(expr: str, node_id: int | None, copy_props: dict | None,
                       copy_version: str = "", context_type: str = "node",
                       edge_sf: int | None = None) -> DSLResult:
    """单原子 classify → 路由求值。使用 dispatch 字典消除 if/elif 链。"""
    lang = classify(expr)
    handler = _DISPATCH.get(lang)
    if handler is not None:
        return await handler(expr, node_id, copy_props, copy_version, context_type, edge_sf)
    # 未知语言类型 → 直接返回原始表达式（兼容性兜底）
    return DSLResult(val=expr, msg=f"unknown lang: {lang}")


async def _exec_dsl_chained(expr: str, node_id: int | None, copy_props: dict | None,
                            copy_version: str = "", context_type: str = "node",
                            edge_sf: int | None = None) -> DSLResult:
    """dsl_chained 类型：$n/$e/$. 链式 DSL。"""
    from . import execute as dsl_exec
    return await dsl_exec.execute(expr, node_id, copy_props, copy_version, context_type, edge_sf)


async def _exec_simple(expr: str, node_id: int | None, copy_props: dict | None,
                       copy_version: str = "", context_type: str = "node",
                       edge_sf: int | None = None) -> DSLResult:
    """simple 类型：键值比较。"""
    if not copy_props:
        return DSLResult(val=False, msg="没有当前对象")
    from . import simple_expr as _atom
    return _atom.evaluate(expr, copy_props)


async def _exec_cypher(expr: str, node_id: int | None, copy_props: dict | None,
                       copy_version: str = "", context_type: str = "node",
                       edge_sf: int | None = None) -> DSLResult:
    """cypher: 前缀 → 直接执行。"""
    from business.reasoning.forward_reason.graph_ops import run_cypher
    c = expr.strip()
    if c.lower().startswith("cypher:"):
        c = c[7:].strip()
    try:
        records = (await run_cypher(c)).get("records", [])
        return DSLResult(val=records, msg="OK", current=records)
    except Exception:
        return DSLResult(val=expr, msg="cypher execution failed", current=None)


async def _exec_func(expr: str, node_id: int | None, copy_props: dict | None,
                     copy_version: str = "", context_type: str = "node",
                     edge_sf: int | None = None) -> DSLResult:
    """execution 类型：{"execution":"FUNC_NAME"} JSON。"""
    from .other_languages.func_converter import parse_func, func_registry
    i = parse_func(expr)
    n = i.get("execution") or i.get("raw", "")
    if fn := func_registry.get(n):
        try:
            fn_result = fn(copy_props or {})
            return DSLResult(val=fn_result, msg="OK", current=fn_result)
        except Exception:
            return DSLResult(val=expr, msg=f"func execution failed: {n}", current=None)
    return DSLResult(val=i, msg="func not found", current=None)


async def _exec_converter(expr: str, node_id: int | None, copy_props: dict | None,
                          copy_version: str = "", context_type: str = "node",
                          edge_sf: int | None = None) -> DSLResult:
    """符号语言 (rdfs/owl2/swrl/shacl/rule) → converter → Cypher → 执行。"""
    lang = classify(expr)
    result = await _run_converter(expr, lang, node_id or 0)
    msg = "OK" if not isinstance(result, str) else "converter returned raw"
    return DSLResult(val=result, msg=msg, current=result)


# ── Dispatch 字典 — lang → handler ──
_DISPATCH = {
    "dsl_chained": _exec_dsl_chained,
    "simple":      _exec_simple,
    "cypher":      _exec_cypher,
    "execution":   _exec_func,
    "rdfs":        _exec_converter,
    "owl2":        _exec_converter,
    "swrl":        _exec_converter,
    "shacl":       _exec_converter,
    "rule":        _exec_converter,
}


async def _run_converter(expr: str, lang: str, node_id: int) -> Any:
    """符号语言 → Cypher → 执行。"""
    from business.reasoning.forward_reason.graph_ops import run_cypher

    cypher = None
    if lang == "owl2":
        from .other_languages.owl2_converter import build_subclass_cypher
        cypher = build_subclass_cypher(node_id)
    elif lang == "swrl":
        from .other_languages.swrl_converter import swrl_to_cypher
        cypher = swrl_to_cypher(expr)
    elif lang == "shacl":
        cypher = expr
    elif lang == "rule":
        cypher = f"MATCH (n) WHERE n.snowflake_id = {node_id} RETURN n"
    elif lang == "rdfs":
        from .other_languages.rdfs_converter import normalize_rdfs
        cypher = normalize_rdfs(expr)

    if cypher:
        try:
            return (await run_cypher(cypher)).get("records", [])
        except Exception:
            return expr
    return expr
