"""
DSL 字符串执行器
================
接收 DSL 字符串 → 解析 → 构建 AST → 编译 Cypher → 执行 → 返回结果。

DSL 是独立的语言翻译器，调用方（推理机、ChatAgent、upload 管道等）通过 lang_classifier.execute() 调用。

DSL 三对象体系
==============
  reasonObj = 推理机传入的当前节点/边 JSON  →  reasonObj.attr("key").next_n("R_xxx")
  $currentObj      = 链当前值（隐式）              →  每步产出自动成为下一步输入
  $         = 副本全局入口                   →  $.filter("[name='xxx']") 全局搜索副本空间

解析函数完全抄袭 jQuery (Sizzle) 原理
=====================================
- 递归下降解析器：每个 token 递归求值，无限嵌套
- 分发表（dispatch table）：方法名 → handler 映射
- 链式返回 this：每步返回对象本身，链无限延续
- 正则 + 平衡括号：引号/括号屏蔽 → 切分 token → 逐个分发
核心函数对应 JQ 概念：
  _splitCurrentChain        → JQ tokenizer（切分 .method(args)）
  _dispatchCurrentMethodAsync → JQ dispatch table（方法分发）
  _evalCurrentNodeAsync     → JQ 递归求值器（$.xxx().yyy()）
  _split_args_balanced      → JQ 参数平衡分割（括号/引号不截断）

DSL 返回值三字段规范
====================
每条 DSL 表达式执行后返回 DSLResult，对应写入三个字段：
  xxx     = 函数       — 如 num > 1
  xxx_msg = 中文返回值  — DSLResult.msg，如 "num不大于1，校验不通过"
  xxx_val = 程序运算值  — DSLResult.val，如 false
节点: ontoL_precondition / ontoL_precondition_msg / ontoL_precondition_val
       ontoL_execution    / ontoL_execution_msg    / ontoL_execution_val
边:   ontoL_condition    / ontoL_condition_msg    / ontoL_condition_val
       ontoL_execution    / ontoL_execution_msg    / ontoL_execution_val
"""

from __future__ import annotations

import ast
import re
from typing import TYPE_CHECKING, Any

from .core.builder import Builder
from .core.compiler import Compiler
from business.ontology.system_fields import field_key
from .utils.parser import parse_conditions
from .utils.compare import (
    fieldName, valDesc, opName, nodeName,
    autoNumber, compare, containsCheck,
    safeNum, safeNumCmp, safeStrCmp, safeNumStr, isNumber,
)

if TYPE_CHECKING:
    from .lang_classifier import DSLResult

# ── 取反标记 — not_() 无参时传递给下游方法取反其布尔结果 ──
_NEGATE_FLAG = object()

async def execute(expr: str, node_id: int | None, copy_props: dict | None, copy_version: str,
                  context_type: str = "node", edge_sf: int | None = None) -> DSLResult:
    """【内部函数】执行单条 DSL 表达式 — 不含 AND/OR 拆分。

    context_type: "node" = $ 是节点, "edge" = $ 是边。
    edge_sf: 当 context_type="edge" 时，边的 snowflake_id。

    调用方应走 lang_classifier.execute()（会先拆 AND/OR 再调本函数）。
    """
    from .lang_classifier import DSLResult as _R

    try:
        s = expr.strip()

        # ── 最前面校验：简单表达式和 $ 引用必须有当前节点 ──
        if not copy_props and node_id is None:
            if "$" not in s or (_is_current_node_ref(s) and not _is_global_filter_ref(s)):
                return _R(val=False, msg="没有当前对象")

        # 不含 $ → 简单表达式
        if "$" not in s:
            from .utils.semantic import _simpleMsg
            from .simple_expr import evaluate as _simpleEval
            r = _simpleEval(s, copy_props or {})
            msg = await _simpleMsg(s, copy_props or {}, r.val)
            r.msg = msg
            return r

        # ── $ 当前节点引用 或 $n/$e/$r 引用 ──
        if _is_current_node_ref(s):
            return await _eval_current_node(s, node_id, copy_props or {},
                                            copy_version, context_type, edge_sf)

        # ── 1. 分离比较符 ──
        chain_str, cmp_op, cmp_rhs = _split_chained_cmp(s)

        # ── 2. 解析链首 ──
        b, kind = _parse_chain_head(chain_str)
        if b is None:
            return _R(val=chain_str, msg="parse error: empty chain head")

        # ── 3. 解析链尾方法 ──
        tail = _parse_chain_tail(chain_str, kind)
        b = _apply_chain_methods(b, tail)

        # ── 4. 执行：走 graph_ops ──
        raw = await _execute_via_graph_ops(b, chain_str, copy_version)

        # ── 5. 中文语义 msg + 比较 ──
        from .utils.semantic import _dslMsg
        if cmp_op is not None:
            result = compare(raw, cmp_op, cmp_rhs)
            msg = await _dslMsg(chain_str, cmp_op, cmp_rhs, result, copy_props, raw)
            return _R(val=result, msg=msg, current=raw)

        msg = await _dslMsg(chain_str, None, None, raw, copy_props)
        return _R(val=raw, msg=msg, current=raw)

    except Exception as e:
        return _R(val=False, msg=f"DSL_ERR: {e}")


# ═══════════════════════════════════════════════════════════
# 正则驱动字符串解析（优先用正则，不用逐字符扫描）
# ═══════════════════════════════════════════════════════════

# 匹配引号包裹的字符串字面量（支持转义 " / '）
_QSTR_RE = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'')

# 比较运算符（双字符优先: !=/>=/<=；单字符: >/<；= 排除 !=/>=/<= 干扰）
_CMP_RE = re.compile(r'!=|[><]=?|(?<![><!])=(?!=)')
# 链尾算术: 匹配  - expr 或  + expr 或  * expr 或  / expr（expr 为数字或 $ 表达式）
_ARITH_RE = re.compile(r'\s*([+\-*/])\s*(.+)\s*$')

# $ 开头的当前节点方法引用: $.attr(...) / $.next_n(...) / $.prev_n(...) / $.limit(N) 等
_CURRENT_NODE_RE = re.compile(
    r'^\$\.(attr|count|sum|avg|max|min|filter|not_|distinct|collect|unwind|contains|has|next_n|next_r|prev_n|prev_r|limit|set)\s*[(]'
)

# 链首符号: $n( / $e( / $r( / $(
_HEAD_RE = re.compile(r'^\$([ner])?')


def _mask_brackets(text: str) -> str:
    """递归消除括号内容 → 等长空格，消除 [cond]/(expr) 内比较符干扰。

    设计: 用最内层括号正则递归替换，直到没有括号为止。
    不用逐字符扫描 — 正则比状态机更简洁可靠。
    """
    # 匹配最内层无嵌套括号（[] 或 ()）
    inner_re = re.compile(r'\[[^\[\]]*\]|\([^()]*\)')
    # 循环: 逐层剥括号 → 替换为等长空格，直到括号清空
    while True:
        replaced = inner_re.sub(lambda m: ' ' * (m.end() - m.start()), text)
        if replaced == text:  # 没有更多括号 → 退出
            break
        text = replaced
    return text


def _split_chained_cmp(s: str) -> tuple[str, str | None, Any]:
    """用正则分离 DSL 表达式链尾比较符 (> < >= <= = !=)。

    算法: 屏蔽引号 + 递归消括号 → 在残余文本中找最后一个比较符 → 切分 lhs/op/rhs。
    正则替代旧版 33 行逐字符扫描循环。
    """
    # 去尾部空白
    stripped = s.rstrip()

    # Step 1: 引号内容 → 等长空格（消除字符串内比较符干扰）
    masked = _QSTR_RE.sub(lambda m: ' ' * (m.end() - m.start()), stripped)

    # Step 2: 括号内容 → 等长空格（递归消除 [cond]/(expr) 内干扰）
    masked = _mask_brackets(masked)

    # Step 3: 在净化后的字符串中找所有比较符位置
    matches = list(_CMP_RE.finditer(masked))
    if not matches:  # 无比较符 → 整个串就是 DSL 链
        return stripped, None, None

    # 取最后一个比较符（链尾比较优先级最高）
    m = matches[-1]
    op = m.group(0)                                  # 比较运算符字符串
    lhs = stripped[:m.start()].strip()               # 左操作数 = DSL 链
    rhs = stripped[m.end():].strip()                 # 右操作数
    return lhs, op, _parse_rhs(rhs)


def _is_current_node_ref(s: str) -> bool:
    """是否 $ 当前节点引用: $.attr(...) / $.count() 等。"""
    return bool(_CURRENT_NODE_RE.match(s))


def _is_global_filter_ref(s: str) -> bool:
    """$.filter(...) 是唯一不依赖当前节点的 $ 链起点。"""
    return bool(re.match(r'^\$\.filter\s*[(]', s.strip()))


async def _eval_current_node(expr: str, node_sf: int | None, copy_props: dict,
                             copy_version: str = "", context_type: str = "node",
                             edge_sf: int | None = None) -> DSLResult:
    """【ASYNC】执行 $ 链式表达式。

    context_type: "node" = $ 是节点, "edge" = $ 是边。
    edge_sf: 当 context_type="edge" 时，边的 snowflake_id（用于 next_n() 找目标节点）。
    """
    from .lang_classifier import DSLResult as _R
    props = copy_props
    if not props and node_sf is not None:
        from business.reasoning.forward_reason.graph_ops import get_node
        node = await get_node(node_sf)
        props = node.get("props", {}) if node else {}

    if not props and node_sf is None and not _is_global_filter_ref(expr):
        return _R(val=False, msg="没有当前对象")

    return await _evalCurrentNodeAsync(expr, props, node_sf=node_sf,
                                       copy_version=copy_version,
                                       context_type=context_type,
                                       edge_sf=edge_sf)


async def _evalCurrentNodeAsync(expr: str, props: dict, node_sf: int | None = None,
                                copy_version: str = "", context_type: str = "node",
                                edge_sf: int | None = None) -> DSLResult:
    """【ASYNC】$ 链式求值核心——支持 next_n/next_r 图遍历 + limit 截断。

    链式模型（jQuery 风格）：
      $.next_n()              → 图遍历，返回下游节点数组 [{...}, ...]
        .limit(1)             → 截断取第一条 {...}
        .attr("num")          → 提取属性值
      $.attr("medium_name")   → 索引属性，返回属性值
        .contains("氯,盐水")  → 操作上一步值，返回 True/False

    链上任何一步返回 False → 函数阻断，后续全 False。
    """
    from .lang_classifier import DSLResult as _R
    if not props and not _is_global_filter_ref(expr):
        return _R(val=False, msg="没有当前对象")

    # 上下文标签（给 LLM 看的）
    ctx_label = "当前边" if context_type == "edge" else "当前节点"

    # DSL 三对象体系：
    #   reasonObj = 推理机传入的当前节点/边 JSON　→　reasonObj.attr("key").next_n("R_xxx")
    #   $currentObj      = 链当前值（隐式），每步产出自动成为下一步输入
    #   $         = 副本全局入口　→　$.filter("[name='xxx']") 全局搜索副本空间
    if expr.startswith("reasonObj."):
        expr = "$." + expr[len("reasonObj."):]

    # 分离链尾比较符 (> < >= <= = !=)
    chain_str, cmp_op, cmp_rhs = _split_chained_cmp(expr)

    # 切分链：$.method1(...).method2(...) → [(method, args), ...]
    chain_methods = _splitCurrentChain(chain_str)
    if not chain_methods:
        # 纯 $ 无方法 → 返回全部属性
        if cmp_op is not None:
            result = compare(props, cmp_op, cmp_rhs)
            _cn = opName(cmp_op)
            _m = f"当前对象全属性{_cn}{cmp_rhs}，校验通过" if result else f"当前对象全属性不{_cn}{cmp_rhs}，校验不通过"
            return _R(val=result, msg=_m, current=props)
        return _R(val=props, msg=f"{ctx_label} 的全部属性: {len(props)} 个字段", current=props)

    # 逐方法执行链：输入 props(JSON对象)，每步产出 val → 下一步的输入
    cur_val = props  # 第一步的输入: 当前对象 JSON
    msgs: list[str] = []

    for method, args in chain_methods:
        cur_val, step_msg = await _dispatchCurrentMethodAsync(
            method, args, cur_val, props,
            node_sf=node_sf, copy_version=copy_version,
            context_type=context_type, edge_sf=edge_sf,
        )
        if step_msg:
            msgs.append(step_msg)
        # 阻断检查：任何一步返回 False → 链断
        if cur_val is False:
            msgs.append("执行中断")
            return _R(val=False, msg=step_msg or "链式执行中断", current=props)

    val = cur_val
    method_of_last = chain_methods[-1][0] if chain_methods else ""

    # 链尾算术运算: $.attr("num") - 1  /  $.attr("a") - $.attr("b")
    # 先屏蔽引号/括号，避免误匹配 [age>-1] / attr("a-b") 内部的 - */
    _arith_masked = _QSTR_RE.sub(lambda m: ' ' * (m.end() - m.start()), chain_str)
    _arith_masked = _mask_brackets(_arith_masked)
    arith_m = _ARITH_RE.search(_arith_masked)
    if arith_m:
        arith_op = arith_m.group(1)
        # 用屏蔽后位置从原始 chain_str 提取右侧值
        rhs_raw = chain_str[arith_m.start(2):].strip()
        # RHS 是 $ 表达式 → 递归求值
        if rhs_raw.startswith("$"):
            r = await _evalCurrentNodeAsync(rhs_raw, props, node_sf, copy_version, context_type, edge_sf)
            arith_val = r.val
        else:
            try:
                arith_val = ast.literal_eval(rhs_raw)
            except (ValueError, SyntaxError):
                return _R(val=False, msg=f"算术运算右侧值无法解析: {rhs_raw}", current=props)
        # val 必须是数字
        try:
            cur_num = float(val)
            rhs_num = float(arith_val)
        except (ValueError, TypeError):
            return _R(val=False, msg=f"算术运算要求数字类型，当前值={valDesc(val)}，右侧={arith_val}，不可运算", current=props)
        if arith_op == "+": val = cur_num + rhs_num
        elif arith_op == "-": val = cur_num - rhs_num
        elif arith_op == "*": val = cur_num * rhs_num
        elif arith_op == "/": val = cur_num / rhs_num
        if val == int(val): val = int(val)
        msgs.append(f"{cur_num}{arith_op}{rhs_num}={val}")

    # 链尾比较符
    if cmp_op is not None:
        result = compare(val, cmp_op, cmp_rhs)
        keyName = str(chain_methods[-1][1][0]) if chain_methods[-1][1] else method_of_last
        fn = fieldName(keyName)
        av = valDesc(val) if not isinstance(val, bool) else str(val)
        on = opName(cmp_op)
        rd = valDesc(result)
        _m = f"{fn}{on}{cmp_rhs}，校验通过" if result else f"{fn}不{on}{cmp_rhs}，校验不通过"
        return _R(val=result, msg=_m, current=props)

    return _R(val=val, msg=f"{ctx_label}属性读取完成", current=props)


def _splitCurrentChain(chain_str: str) -> list[tuple[str, list]]:
    """切分 $.method1(args1).method2(args2)... → [(method, args), ...]。

    例: '$.attr("medium_name").contains("氯,盐水")' → [('attr',['medium_name']), ('contains',['氯,盐水'])]
    """
    s = chain_str.strip()
    if not s.startswith("$."):
        return []
    s = s[2:]  # 去掉 "$." → "attr("key").contains("kw")"

    # 第一个方法：无前导点
    first_m = re.compile(r'^(\w+)\s*[(]')
    m = first_m.match(s)
    if not m:
        return []

    methods: list[tuple[str, list]] = []
    pos = 0

    # 循环切分：第一轮无前导点，后续轮有 .
    while pos < len(s):
        # 第一轮复用 first_m，后续用 .method(
        if pos == 0:
            match = m
        else:
            match = re.match(r'\.(\w+)\s*[(]', s[pos:])
        if not match:
            break
        method = match.group(1)
        paren_start = pos + match.end() - 1  # '(' 在 s 中的位置
        inner, idx = _extract_balanced_parens(s[paren_start:])
        if inner is None:
            break
        # JQ 风格：arg 含 $ 表达式则保留原始字符串延迟递归求值
        raw_inner = inner or ""
        if "$" in raw_inner:
            methods.append((method, [("__raw__", raw_inner)]))
        else:
            args = _parse_method_args(raw_inner)
            methods.append((method, args))
        pos = paren_start + idx + 1

    if s[pos:].strip():
        raise ValueError(f"DSL 链式语法错误: 未识别片段 '{s[pos:].strip()[:40]}'")

    return methods


async def _evalRawArgs(args: list, props: dict, node_sf: int | None,
                       copy_version: str, context_type: str, edge_sf: int | None) -> list:
    """JQ 风格：求值含 $ 表达式的 raw args → 返回解析后的参数列表。"""
    if not (args and isinstance(args[0], tuple) and args[0][0] == "__raw__"):
        return list(args)

    values: list = []
    raw = str(args[0][1])
    if not raw:
        return values
    for p in _split_args_balanced(raw):
        p = p.strip()
        if p.startswith("$"):
            r = await _evalCurrentNodeAsync(p, props, node_sf, copy_version, context_type, edge_sf)
            values.append(r.val)
        else:
            try:
                values.append(ast.literal_eval(p))
            except (ValueError, SyntaxError):
                values.append(p)
    return values


async def _dispatchCurrentMethodAsync(method: str, args: list, cur_val: Any, root_props: dict,
                                         node_sf: int | None = None, copy_version: str = "",
                                         context_type: str = "node",
                                         edge_sf: int | None = None) -> tuple[Any, str]:
    """【ASYNC】单个 $ 链式方法分发。cur_val 是上一步产出的 JSON/值。

    统一约定：所有遍历方法 (next_n/next_r) 返回数组 [{...}, ...]，不返回单个 dict。
    用 .limit(1) 取第一个。

    返回 (val, msg)。val=False 表示阻断。
    """
    # ── next_n: 沿边遍历到下游节点 ──
    if method == "next_n":
        rel_type = str(args[0]) if args else "*"
        fn = fieldName(rel_type) if rel_type != "*" else "所有边"

        # 从边出发：查边的目标节点
        if context_type == "edge":
            if edge_sf is not None:
                from business.reasoning.forward_reason.graph_ops import run_cypher
                # 查边的目标节点
                scope = "e.copy_version = $cv AND m.copy_version = $cv" if copy_version else "(e.copy_version IS NULL OR e.copy_version = '') AND (m.copy_version IS NULL OR m.copy_version = '')"
                q = f"MATCH ()-[e]->(m) WHERE e.snowflake_id = $ef AND {scope} RETURN properties(m) AS props"
                records = (await run_cypher(q, {"ef": edge_sf, **({"cv": copy_version} if copy_version else {})})).get("records", [])
                results = [dict(r.get("props", {})) for r in records]
                # next_n 永远返回数组
                if not results:
                    return False, f"$.next_n({rel_type}) → 边目标节点不存在，函数阻断"
                return results, f"$.next_n({rel_type}) → {len(results)} 个目标节点"
            return False, "$.next_n() → 边上下文缺少 edge_sf，函数阻断"

        # 从节点出发：查下游所有出边节点
        if node_sf is not None:
            from business.reasoning.forward_reason.graph_ops import get_outgoing_inference_edges, get_outgoing_by_rel_type
            if rel_type != "*":
                edges = await get_outgoing_by_rel_type(node_sf, rel_type, copy_version)
            else:
                edges = await get_outgoing_inference_edges(node_sf, copy_version)
            # 收集下游节点 props → 数组（去重按 snowflake_id）
            seen: set[int] = set()
            results: list[dict] = []
            for e in edges:
                tid = e.get("id")
                if tid is not None and tid not in seen:
                    seen.add(tid)
                    results.append(dict(e.get("props", e)))
            count = len(results)
            if not results:
                return False, f"$.next_n({rel_type}) → 无下游节点（{fn}），函数阻断"
            return results, f"$.next_n({rel_type}) → {count} 个下游节点"

        return False, "$.next_n() → 缺少 node_sf，函数阻断"

    # ── next_r: 获取关系对象数组 ──
    if method == "next_r":
        rel_type = str(args[0]) if args else "*"
        fn = fieldName(rel_type) if rel_type != "*" else "所有边"

        if context_type == "edge":
            if edge_sf is not None:
                from business.reasoning.forward_reason.graph_ops import get_clone_edge_by_snowflake_id, get_edge_by_snowflake_id
                edge = await (get_clone_edge_by_snowflake_id(copy_version, edge_sf) if copy_version else get_edge_by_snowflake_id(edge_sf))
                if edge:
                    # get_edge_by_snowflake_id 返回 rel_props，与 node 路径一致
                    return [dict(edge.get("rel_props", edge))], f"$.next_r({rel_type}) → 1 条关系"
                return False, f"$.next_r({rel_type}) → 边不存在，函数阻断"
            return False, "$.next_r() → 边上下文缺少 edge_sf，函数阻断"

        if node_sf is not None:
            from business.reasoning.forward_reason.graph_ops import get_outgoing_by_rel_type, get_outgoing_inference_edges
            if rel_type != "*":
                rels = await get_outgoing_by_rel_type(node_sf, rel_type, copy_version)
            else:
                rels = await get_outgoing_inference_edges(node_sf, copy_version)
            # 返回边属性数组
            results = [dict(r.get("rel_props", r)) for r in rels]
            count = len(results)
            if not results:
                return False, f"$.next_r({rel_type}) → 无下游关系（{fn}），函数阻断"
            return results, f"$.next_r({rel_type}) → {count} 条关系"
        return False, "$.next_r() → 缺少 node_sf，函数阻断"

    # ── prev_n: 沿入边遍历到上游节点（next_n 的反义）──
    if method == "prev_n":
        rel_type = str(args[0]) if args else "*"
        fn = fieldName(rel_type) if rel_type != "*" else "所有边"

        # 从边出发：查边的源节点（上游节点）
        if context_type == "edge":
            if edge_sf is not None:
                from business.reasoning.forward_reason.graph_ops import run_cypher
                # 查边的源节点
                scope = "e.copy_version = $cv AND a.copy_version = $cv" if copy_version else "(e.copy_version IS NULL OR e.copy_version = '') AND (a.copy_version IS NULL OR a.copy_version = '')"
                q = f"MATCH (a)-[e]->() WHERE e.snowflake_id = $ef AND {scope} RETURN properties(a) AS props"
                records = (await run_cypher(q, {"ef": edge_sf, **({"cv": copy_version} if copy_version else {})})).get("records", [])
                results = [dict(r.get("props", {})) for r in records]
                # prev_n 永远返回数组
                if not results:
                    return False, f"$.prev_n({rel_type}) → 边源节点不存在，函数阻断"
                return results, f"$.prev_n({rel_type}) → {len(results)} 个源节点"
            return False, "$.prev_n() → 边上下文缺少 edge_sf，函数阻断"

        # 从节点出发：查上游所有入边节点
        if node_sf is not None:
            from business.reasoning.forward_reason.graph_ops import get_incoming_inference_edges, get_incoming_by_rel_type
            if rel_type != "*":
                edges = await get_incoming_by_rel_type(node_sf, rel_type, copy_version)
            else:
                edges = await get_incoming_inference_edges(node_sf, copy_version)
            # 收集上游节点 props → 数组（去重按 snowflake_id）
            seen: set[int] = set()
            results: list[dict] = []
            for e in edges:
                tid = e.get("id")
                if tid is not None and tid not in seen:
                    seen.add(tid)
                    results.append(dict(e.get("props", e)))
            count = len(results)
            if not results:
                return False, f"$.prev_n({rel_type}) → 无上游节点（{fn}），函数阻断"
            return results, f"$.prev_n({rel_type}) → {count} 个上游节点"

        return False, "$.prev_n() → 缺少 node_sf，函数阻断"

    # ── prev_r: 获取入边关系对象数组（next_r 的反义）──
    if method == "prev_r":
        rel_type = str(args[0]) if args else "*"
        fn = fieldName(rel_type) if rel_type != "*" else "所有边"

        if context_type == "edge":
            if edge_sf is not None:
                from business.reasoning.forward_reason.graph_ops import get_clone_edge_by_snowflake_id, get_edge_by_snowflake_id
                edge = await (get_clone_edge_by_snowflake_id(copy_version, edge_sf) if copy_version else get_edge_by_snowflake_id(edge_sf))
                if edge:
                    # get_edge_by_snowflake_id 返回 rel_props，与 node 路径一致
                    return [dict(edge.get("rel_props", edge))], f"$.prev_r({rel_type}) → 1 条关系"
                return False, f"$.prev_r({rel_type}) → 边不存在，函数阻断"
            return False, "$.prev_r() → 边上下文缺少 edge_sf，函数阻断"

        if node_sf is not None:
            from business.reasoning.forward_reason.graph_ops import get_incoming_by_rel_type, get_incoming_inference_edges
            if rel_type != "*":
                rels = await get_incoming_by_rel_type(node_sf, rel_type, copy_version)
            else:
                rels = await get_incoming_inference_edges(node_sf, copy_version)
            # 返回入边属性数组
            results = [dict(r.get("rel_props", r)) for r in rels]
            count = len(results)
            if not results:
                return False, f"$.prev_r({rel_type}) → 无上游关系（{fn}），函数阻断"
            return results, f"$.prev_r({rel_type}) → {count} 条关系"
        return False, "$.prev_r() → 缺少 node_sf，函数阻断"

    # ── limit: 截断数组前 N 条 ──
    if method == "limit":
        n = int(args[0]) if args else 1
        if isinstance(cur_val, list):
            trimmed = cur_val[:n]
            return trimmed, f"$.limit({n}) → {len(cur_val)}→{len(trimmed)} 条"
        # 非数组 → 不变
        return cur_val, f"$.limit({n}) → 非数组不变"

    # ── has: 仅作用于根 JSON（第一步）──
    if method == "has":
        negate = False
        if isinstance(cur_val, tuple) and len(cur_val) == 2 and cur_val[0] is _NEGATE_FLAG:
            negate = True; cur_val = cur_val[1]
        key = str(args[0]) if args else ""
        fn = fieldName(key)
        exists = field_key(root_props, key) in root_props
        if negate:
            return not exists, f"$.not_().has({key}) → 属性 {fn} {'存在（取反阻断）' if exists else '缺失（取反通过）'}"
        if exists:
            return True, f"$.has({key}) → 属性 {fn} 存在"
        return False, f"$.has({key}) → 属性 {fn} 缺失"

    # ── attr: 从当前 JSON 取值 ──
    if method == "attr":
        if not args:
            return cur_val, f"$.attr() → 全部属性"
        key = str(args[0])
        if key == "*":
            return cur_val, f"$.attr(*) → 全部属性"
        fn = fieldName(key)
        if isinstance(cur_val, list):
            # 数组 → 取第一条的 key（与 $n() 路径 .attr() 取 rows[0] 一致）
            if not cur_val:
                return False, f"$.attr({key}) → 数组为空，函数阻断"
            # 收集每条记录的 key 值 → 数组
            vals: list = []
            for item in cur_val:
                if isinstance(item, dict):
                    v = item.get(field_key(item, key))
                    vals.append(autoNumber(v) if v is not None else None)
                else:
                    vals.append(None)
            # 取了 limit(1) 的单条 → 直接返回标量
            if len(vals) == 1:
                v0 = vals[0]
                if v0 is None:
                    return False, f"$.attr({key}) → 属性 {fn} 不存在，函数阻断"
                return v0, f"$.attr({key}) → {fn}({valDesc(v0)})"
            return vals, f"$.attr({key}) → {fn}({len(vals)} 条)"
        if isinstance(cur_val, dict):
            v = cur_val.get(field_key(cur_val, key))
            if v is None:
                return False, f"$.attr({key}) → 属性 {fn} 不存在，函数阻断"
            val = autoNumber(v)
            return val, f"$.attr({key}) → {fn}({valDesc(val)})"
        # cur_val 不是 dict/list → 无法 attr
        return False, f"$.attr({key}) → 当前值不支持取属性，函数阻断"

    # ── contains: 操作上一步值（必须是 attr 产出的字符串/数值）──
    if method == "contains":
        negate = False
        if isinstance(cur_val, tuple) and len(cur_val) == 2 and cur_val[0] is _NEGATE_FLAG:
            negate = True; cur_val = cur_val[1]
        if not args:
            return False, "$.contains() → 缺少参数，函数阻断"
        keywords = [kw.strip() for kw in str(args[0]).split(",") if kw.strip()]
        if not keywords:
            return False, "$.contains() → 关键词为空，函数阻断"
        kw_str = "/".join(keywords)
        if cur_val is False or cur_val is None:
            return False, f"$.{'not_().' if negate else ''}contains({kw_str}) → 上一步无值，函数阻断"
        # cur_val 是数组 → 任一元素的字符串形式包含关键词
        if isinstance(cur_val, list):
            result = any(any(kw in str(item) for kw in keywords) for item in cur_val)
            if negate:
                if result:
                    return False, f"$.not_().contains({kw_str}) → 命中禁用项"
                return True, f"$.not_().contains({kw_str}) → 未命中（通过）"
            if result:
                return True, f"$.contains({kw_str}) → 命中"
            return False, f"$.contains({kw_str}) → 未命中"
        result = any(kw in str(cur_val) for kw in keywords)
        if negate:
            if result:
                return False, f"$.not_().contains({kw_str}) → 命中禁用项"
            return True, f"$.not_().contains({kw_str}) → 未命中（通过）"
        if result:
            return True, f"$.contains({kw_str}) → 命中"
        return False, f"$.contains({kw_str}) → 未命中"

    # ── count: 计数 ──
    if method == "count":
        if isinstance(cur_val, list):
            n = len(cur_val)
            return n, f"$.count() → {n} 条"
        if isinstance(cur_val, dict):
            n = len(cur_val)
            return n, f"$.count() → {n} 个属性"
        return 1, f"$.count() → 1"

    # ── sum/avg/max/min: 聚合 ──
    if method in ("sum", "avg", "max", "min"):
        key = str(args[0]) if args else ""
        fn = fieldName(key)
        if isinstance(cur_val, list):
            # 从数组提取 key 的数值列表 → 聚合
            nums = [safeNum(r.get(field_key(r, key))) for r in cur_val
                    if isinstance(r, dict) and r.get(field_key(r, key)) is not None]
            nums = [n for n in nums if n is not None]
            if not nums:
                return False, f"$.{method}({key}) → 属性 {fn} 无有效数值，函数阻断"
            if method == "sum":
                return sum(nums), f"$.sum({key}) → {fn}={sum(nums)}"
            if method == "avg":
                return sum(nums) / len(nums), f"$.avg({key}) → {fn}={sum(nums) / len(nums)}"
            if method == "max":
                return max(nums), f"$.max({key}) → {fn}={max(nums)}"
            if method == "min":
                return min(nums), f"$.min({key}) → {fn}={min(nums)}"
        if isinstance(cur_val, dict):
            raw = cur_val.get(field_key(cur_val, key))
            num = safeNum(raw) if raw is not None else None
            if num is None:
                return False, f"$.{method}({key}) → 属性 {fn} 无有效数值，函数阻断"
            return num, f"$.{method}({key}) → {fn}={num}"
        return False, f"$.{method}({key}) → 当前值不支持聚合，函数阻断"

    # ── filter/not_: 条件过滤（操作 dict 列表）──
    if method == "filter":
        # $ = 副本空间全局入口，$.filter() 永远全局搜索节点
        raw_cond = str(args[0]).strip() if args else ""
        cond_str = raw_cond if raw_cond.startswith("[") else f"[{raw_cond}]"
        conds = parse_conditions(cond_str, strict=True)
        from business.reasoning.forward_reason.graph_ops import get_driver as _gd2
        cv_cond = 'n.copy_version = $cv' if copy_version else '(n.copy_version IS NULL OR n.copy_version = '')'
        drv = await _gd2()
        async with drv.session() as ns:
            r = await ns.run(
                f'MATCH (n) WHERE {cv_cond} '
                'RETURN properties(n) AS props, n.snowflake_id AS sf',
                **({"cv": copy_version} if copy_version else {}),
            )
            nodes = [dict(row) for row in await r.data()]
        rows = []
        for row in nodes:
            props = dict(row.get("props", {}))
            props["_dsl_node_id"] = row.get("sf")
            rows.append(props)
        rows = _py_filter(rows, conds)
        if not rows:
            return False, f"$.filter() → 全局搜索未找到匹配节点，函数阻断"
        return rows, f"$.filter() → 全局搜索找到 {len(rows)} 个节点"

    if method == "not_":
        # 无参 → 取反标记，传递给下游 contains/has 等方法取反其布尔结果
        if not args:
            return (_NEGATE_FLAG, cur_val), f"$.not_() → 取反标记"
        # 有参 → 条件排除（精确匹配），操作 dict 列表
        raw_cond = str(args[0]).strip()
        cond_str = raw_cond if raw_cond.startswith("[") else f"[{raw_cond}]"
        conds = parse_conditions(cond_str, strict=True)
        if isinstance(cur_val, list):
            excluded = _py_not(cur_val, conds)
            if not excluded:
                return False, f"$.not_() → 全部排除，函数阻断"
            return excluded, f"$.not_() → 排除后 {len(excluded)} 条"
        if isinstance(cur_val, dict):
            return cur_val if _py_not([cur_val], conds) else False, f"$.not_() → {'排除' if _py_not([cur_val], conds) else '未排除, 函数阻断'}"
        return False, f"$.not_() → 当前值不支持排除，函数阻断"

    # ── set: 写属性到 DB（args 支持嵌套 $ 表达式）──
    if method == "set":
        from business.reasoning.forward_reason.graph_ops import update_node_props
        rargs = await _evalRawArgs(args, root_props, node_sf, copy_version, context_type, edge_sf)
        key = rargs[0] if len(rargs) > 0 else None
        val = rargs[1] if len(rargs) > 1 else None
        if key is None:
            return False, "$.set() → 缺少 key，函数阻断"
        # 确定目标节点的 snowflake_id
        target_sf = node_sf
        if isinstance(cur_val, list) and cur_val:
            target_sf = cur_val[0].get("_dsl_node_id", cur_val[0].get("snowflake_id", node_sf))
        elif isinstance(cur_val, dict):
            target_sf = cur_val.get("_dsl_node_id", cur_val.get("snowflake_id", node_sf))
        if target_sf is None:
            return False, "$.set() → 目标节点缺少 snowflake_id，函数阻断"
        await update_node_props(target_sf, {key: val})
        # JQ 风格：set 返回当前对象，链不断
        if isinstance(cur_val, list) and cur_val:
            cur_val[0][key] = val
        elif isinstance(cur_val, dict):
            cur_val[key] = val
        return cur_val, f"$.set({key}, {val}) → 已写入"

    # ── unknown ──
    return False, f"DSL 不支持的方法: $.{method}()"


def _parse_rhs(raw: str) -> Any:
    """解析比较符右侧值: 700 → int, 3.14 → float, 'done' → str。"""
    try:
        return ast.literal_eval(raw)
    except (ValueError, SyntaxError):
        return raw  # 非 Python 字面量 → 原样返回


def _parse_chain_head(chain_str: str) -> tuple[Builder | None, str]:
    """用正则 + 括号平衡解析链首 $n(...)/$e(...)/$r(...)/$(...)。

    返回: (Builder, kind) — kind 为 'node' 或 'edge'。
    """
    # 匹配 $n/$e/$r/$( 前缀
    m = _HEAD_RE.match(chain_str)
    if not m:
        return None, ""

    # kind: $n→node, $e/$r→edge, $(→node
    prefix = m.group(1)  # 'n', 'e', 'r', or None
    kind = {"n": "node", "e": "edge", "r": "edge"}.get(prefix, "node")

    # 括号平衡提取 $n( ... ) 内的选择器参数
    start = m.end()
    inner, _ = _extract_balanced_parens(chain_str[start:])
    if inner is None:
        return None, ""

    # 参数解析: \# → # 转义（#=图内ID查询）
    if isinstance(inner, str):
        inner = inner.replace('\\#', '#')
    create_match = re.fullmatch(r'\s*<([^<>]+)>\s*(?:,\s*(\{.*\}))?\s*', inner, re.S)
    if create_match:
        label = create_match.group(1).strip()
        props_text = create_match.group(2)
        if props_text is None:
            return Builder(kind=kind).select(f"<{label}>"), kind
        try:
            props = ast.literal_eval(props_text)
        except (ValueError, SyntaxError) as exc:
            raise ValueError(f"创建节点属性必须是字典: {exc}") from exc
        if not isinstance(props, dict):
            raise ValueError("创建节点属性必须是字典")
        return Builder(kind=kind).select(f"<{label}>", props), kind
    try:
        args = ast.literal_eval(inner)
    except (ValueError, SyntaxError):
        args = inner

    b = Builder(kind=kind)
    if isinstance(args, tuple):
        return b.select(*args), kind
    if isinstance(args, str) and args.strip().startswith("#"):
        ids = tuple(part.strip() for part in args.split(",") if part.strip())
        return b.select(*ids), kind
    return b.select(args), kind


def _parse_chain_tail(chain_str: str, kind: str) -> str:
    """用正则取链首 $n(...) 之后的尾部 (.method(args)...)。
    先跳过头部的 $n(...)，返回剩余的方法链字符串。
    """
    m = _HEAD_RE.match(chain_str)
    if not m:
        return ""
    # 跳过 $n( ... ) 这整段
    start = m.end()
    _, idx = _extract_balanced_parens(chain_str[start:])
    if idx < 0:
        return ""
    return chain_str[start + idx + 1:]


def _extract_balanced_parens(s: str) -> tuple[str | None, int]:
    """提取字符串开头的 (...) 内平衡匹配的内容。返回 (inner, 闭括号索引)。

    例: 'name") > 700' → ('name', 7)
         '"a,b)"'      → ('"a,b)"', 4)
         '()tail'       → ('', 1)

    设计: 逐字符扫描 + 引号感知 + 转义感知。Python 无递归正则，
    括号平衡必须手工计数。
    """
    if not s or s[0] != '(':  # 必须以 '(' 开头
        return None, -1

    # 状态变量
    depth = 1       # 括号嵌套深度（已消费开 '('）
    escaped = False # 转义状态（\\ 后的字符无视语义）
    quote = ''      # 引号状态（''=不在引号内, 否则为 '"' 或 "'"）

    # 逐字符扫描: 跳过引号内和转义符，只计数括号深度
    for i in range(1, len(s)):
        ch = s[i]
        if escaped:                  # 前一个字符是 \ → 当前字符无效
            escaped = False
            continue
        if ch == '\\':               # 反斜杠 → 下一字符被转义
            escaped = True
            continue
        if quote:                    # 在引号内 → 只等闭引号
            if ch == quote:
                quote = ''
            continue
        if ch in ('"', "'"):         # 进入引号
            quote = ch
            continue
        if ch == '(':                # 嵌套开括号
            depth += 1
        elif ch == ')':              # 闭括号: depth-1, 归零则匹配完成
            depth -= 1
            if depth == 0:
                return s[1:i], i     # 返回 inner 和闭括号的索引
    return None, -1


def _apply_chain_methods(b: Builder, tail: str) -> Builder:
    """用正则解析 .method(args) 链并应用到 Builder。
    循环提取 .method() → 解析参数 → 分发 → 剩余串继续。
    """
    remaining = tail
    max_loop = 50  # 安全上限，防止死循环
    while remaining.startswith(".") and max_loop > 0:
        max_loop -= 1
        # 正则匹配 .method(
        m = re.match(r"^\.(\w+)[(]", remaining)
        if not m:
            break
        method = m.group(1)
        # 括号平衡取参数内容
        inner, end_idx = _extract_balanced_parens(remaining[m.end() - 1:])
        if inner is None:
            break

        # 参数解析 → 方法分发
        args = _parse_method_args(inner)
        b = _dispatch_method(b, method, args)
        # 截断: 移除已处理的方法调用
        remaining = remaining[m.end() + end_idx:]
    if remaining.strip():
        raise ValueError(f"DSL 链式语法错误: 未识别片段 '{remaining.strip()[:40]}'")
    if max_loop == 0 and remaining.startswith("."):
        raise ValueError("DSL 链式调用超过 50 步上限")
    return b


def _split_args_balanced(s: str) -> list[str]:
    """按逗号分割参数，括号/引号内不截断。支持嵌套 $() 表达式。"""
    parts: list[str] = []
    depth = 0
    quote = ""
    escaped = False
    start = 0
    for i, ch in enumerate(s):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and quote:
            escaped = True
            continue
        if quote:
            if ch == quote:
                quote = ""
            continue
        if ch in ("'", '"'):
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif ch == ',' and depth == 0:
            parts.append(s[start:i])
            start = i + 1
    parts.append(s[start:])
    return parts


def _parse_method_args(args_str: str) -> list:
    """用正则解析方法参数字符串 → Python 值列表。
    按逗号分割，引号内的逗号不被截断。
    """
    if not args_str.strip():
        return []
    args = []
    # 正则: 匹配引号字符串（支持转义）或非逗号字符序列
    # [^,'"]+ 不碰引号——留给 quote 模式完整匹配 "val1,val2,val3"
    for a in _split_args_balanced(args_str):
        a = a.strip()
        if not a:
            continue
        try:
            args.append(ast.literal_eval(a))
        except (ValueError, SyntaxError):
            args.append(a)  # 非 Python 字面量 → 原样
    return args


def _dispatch_method(b: Builder, method: str, args: list) -> Builder:
    """方法名 + 参数 → Builder 方法调用（薄分发层）。"""
    # attr/val: 属性读写（无参=*，有参=指定key）
    if method in ("attr", "val"):
        return b.attr(*args) if args else b.attr("*")
    # filter/not_: 条件过滤/排除
    elif method == "filter":
        return b.filter(*args) if args else b
    elif method == "not_":
        return b.not_(*args) if args else b
    # 结果控制
    elif method == "limit":
        return b.limit(args[0]) if args else b
    elif method == "order_by":
        return b.order_by(args[0]) if args else b
    # 聚合
    elif method == "count":
        return b.count()
    # 遍历
    elif method == "next_n":
        return b.next_n(*args) if args else b
    elif method == "next_r":
        return b.next_r(*args) if args else b
    elif method == "prev_n":
        return b.prev_n(*args) if args else b
    elif method == "prev_r":
        return b.prev_r(*args) if args else b
    # 集合操作
    elif method == "distinct":
        return b.distinct(args[0]) if args else b
    elif method == "collect":
        return b.collect(args[0]) if args else b
    elif method == "unwind":
        return b.unwind(args[0]) if args else b
    # 图写入（删除/清空）
    elif method == "remove":
        return b.remove()
    elif method == "detach":
        return b.detach()
    elif method == "empty":
        return b.empty()
    # 聚合（参数化）
    elif method == "sum":
        return b.sum(args[0]) if args else b
    elif method == "avg":
        return b.avg(args[0]) if args else b
    elif method == "max":
        return b.max(args[0]) if args else b
    elif method == "min":
        return b.min(args[0]) if args else b
    # ── 终端操作：在上一步返回值上执行检查 ──
    elif method == "contains":
        return b.contains(args[0]) if args else b
    elif method == "has":
        return b.has(args[0]) if args else b
    # ── 未知方法 → 报错，不静默丢弃 ──
    raise ValueError(f"DSL 不支持的方法: .{method}() — 表达式片段 '.{method}' 无效，请检查拼写")
    return b  # unreachable


async def _execute_via_graph_ops(builder, chain_str: str = "", copy_version: str = "") -> Any:
    """用 graph_ops 现有函数执行，不走 Cypher 编译。"""
    from business.reasoning.forward_reason.graph_ops import get_node, search_nodes, get_relationships
    ast_nodes = builder.ctx.ast_nodes
    if not ast_nodes:
        return None

    first = ast_nodes[0]
    result = None

    # 链中是否含遍历方法（next_n/prev_n/next_r/prev_r）→ 含则不能走 Case 1 短路，需走 Cypher 遍历
    _has_traverse = any(
        type(n).__name__ in ("TraverseNode", "TraverseRelNode") for n in ast_nodes
    )

    # ── Case 1: $n(#ID).attr("key") → 按 ID 查 → 取属性（仅当链中无遍历方法时）──
    if hasattr(first, 'ids') and first.ids and not _has_traverse:
        nid = int(first.ids[0])
        if copy_version:
            from business.reasoning.forward_reason.graph_ops import (
                get_clone_by_snowflake_id,
                get_clone_by_source_id,
            )
            node = await get_clone_by_snowflake_id(copy_version, nid)
            if node is None:
                node = await get_clone_by_source_id(copy_version, nid)
        else:
            node = await get_node(nid)
        if not node:
            return None
        props = node.get("props", {}) if isinstance(node, dict) else {}
        m = re.search(r'''\.attr\(["'](\w+)["']\)''', chain_str)
        if m:
            v = props.get(field_key(props, m.group(1)))
            result = autoNumber(v) if v is not None else None
        else:
            result = props  # no .attr() → return full props dict (for .has())
        return _applyTerminalOps(builder, result)

    # ── Case 2: $n("name") / $n("[prop=val]") / $e(...) → 搜索 → 过滤 → 遍历 → 投影 ──
    rows = await _execute_search_path(ast_nodes, chain_str, copy_version)

    if rows is not None and not isinstance(rows, list):
        # scalar result from _py_process_rows (e.g. attr value, count)
        return _applyTerminalOps(builder, rows)

    # ── Case 3: 边查询 / 复杂遍历 → 编译 Cypher → 执行 ──
    if rows is None or not rows:
        from business.reasoning.forward_reason.graph_ops import run_cypher
        from .core.compiler import Compiler
        cypher, params = Compiler().compile_with_params(builder.ctx, copy_version=copy_version)
        if cypher:
            cypher_result = await run_cypher(cypher, params)
            rows = cypher_result.get("records", [])
        else:
            return None
        # 从 Cypher 原始列记录中提取 ReturnNode 的投影值（单字段 → 标量）
        rows = _project_cypher_result(ast_nodes, rows)

    return _applyTerminalOps(builder, rows)


def _project_cypher_result(ast_nodes: list, rows: list) -> Any:
    """从 Cypher 原始记录提取投影值。

    - AggNode（count/sum/avg/max/min）→ 单行单列，取第一个值（标量）
    - ReturnNode 单字段投影（.attr("key")）→ 提取列值（标量）
    - ReturnNode 通配投影（.attr("*")）→ 解包 {n2: {props}} 为 {props}
    - 多字段投影 / 无投影 → 原样返回
    """
    if not rows or not isinstance(rows, list):
        return rows
    # 遍历 AST 找 ReturnNode 和 AggNode
    ret = None
    agg = None
    for n in ast_nodes:
        tn = type(n).__name__
        if tn == "ReturnNode":
            ret = n
        elif tn == "AggNode":
            agg = n
    # AggNode: 聚合结果永远是单行单列，取第一个值
    if agg is not None:
        r0 = rows[0] if rows else None
        if isinstance(r0, dict) and r0:
            return autoNumber(next(iter(r0.values())))
        return None
    if ret is None:
        return rows
    projs = getattr(ret, 'projections', ['*']) or ['*']
    # 通配投影 → 解包 {n2: <Node>} 为 props dict（单条）或 [{props}, ...]
    if projs == ['*']:
        alias = getattr(ret, 'alias', '')
        if alias:
            extracted = []
            for r in rows:
                if isinstance(r, dict) and alias in r:
                    v = r[alias]
                    # neo4j Node 对象 → JSON 可序列化 props dict（dict(node) 直接可转）
                    if not isinstance(v, dict):
                        try:
                            v = dict(v)
                        except Exception:
                            pass
                    extracted.append(v)
            if len(extracted) == 1:
                return extracted[0]
            if extracted:
                return extracted
        return rows
    # 单字段投影 → 提取列值
    if len(projs) == 1:
        alias = getattr(ret, 'alias', '')
        key = f"{alias}.{projs[0]}" if alias else projs[0]
        vals = [r.get(key, next(iter(r.values()), None)) for r in rows if isinstance(r, dict) and r]
        return autoNumber(vals[0]) if vals else None
    return rows


def _applyTerminalOps(builder, value: Any) -> Any:
    """统一终端后处理：.contains() / .has() 检查。"""
    # .has("KEY") → 属性存在性
    if getattr(builder, '_has_key', None):
        key = builder._has_key
        if isinstance(value, dict):
            return field_key(value, key) in value
        if isinstance(value, list) and value:
            r0 = value[0]
            return field_key(r0, key) in r0 if isinstance(r0, dict) else False
        return False
    # .contains("k1,k2") → 关键词匹配（在 value 上执行）
    if getattr(builder, '_contains_kw', None):
        keywords = [k.strip() for k in str(builder._contains_kw).split(",") if k.strip()]
        return containsCheck(value, keywords)
    return value


async def _execute_search_path(ast_nodes: list, chain_str: str, copy_version: str = "") -> Any:
    """用 Python 侧搜索路径执行 $n("name").filter().next_n().limit().attr() 等。

    支持: MatchNode, MatchByPropNode, MatchEdgeNode,
          FilterNode, NotNode, TraverseNode,
          LimitNode, OrderByNode, ReturnNode, AggNode.
    """
    from business.reasoning.forward_reason.graph_ops import get_node, search_nodes

    first = ast_nodes[0]

    # ── 按名称搜索 ──
    search_name = getattr(first, 'name_val', None) if hasattr(first, 'name_val') else None
    if search_name:
        results = await search_nodes(search_name, limit=500, copy_version=copy_version)
        rows = [dict(r.get("props", r)) for r in results]
        return _py_process_rows(rows, ast_nodes[1:])

    # ── 按属性匹配（$n('[prop=val]')）→ 走 Cypher ──
    if type(first).__name__ == "MatchByPropNode":
        return None  # 让调用方走 Case 3 Cypher

    # ── 边查询 → 走 Cypher ──
    if type(first).__name__ in ("MatchEdgeNode", "MatchEdgeByIdNode", "MatchEdgeByPropNode"):
        return None  # 让调用方走 Case 3 Cypher

    # ── 遍历起点 → 先查节点再遍历 ──
    if type(first).__name__ == "TraverseNode":
        return None  # 让调用方走 Case 3 Cypher

    return None


def _py_process_rows(rows: list[dict], ops: list) -> Any:
    """Python 侧处理 AST 操作链：filter → not → traverse → order → limit → return/aggregate。"""
    for node in ops:
        t = type(node).__name__

        if t == "FilterNode":
            rows = _py_filter(rows, node.conditions)
        elif t == "NotNode":
            rows = _py_not(rows, node.conditions)
        elif t == "TraverseNode":
            rows = _py_traverse(rows, node)
        elif t == "TraverseRelNode":
            rows = _py_traverse_rel(rows, node)
        elif t == "OrderByNode":
            rows = _py_order_by(rows, node)
        elif t == "LimitNode":
            rows = rows[:node.n]
        elif t == "ReturnNode":
            projs = getattr(node, 'projections', ['*']) or ['*']
            if projs == ['*']:
                return rows[0] if rows and len(rows) == 1 else rows
            if rows:
                r0 = rows[0]
                vals = [r0.get(field_key(r0, p)) for p in projs if field_key(r0, p) in r0]
                return autoNumber(vals[0]) if vals else None
            return None
        elif t == "AggNode":
            func = getattr(node, 'execution', 'count')
            prop = getattr(node, 'prop', '')
            if func == 'count':
                return len(rows)
            if func in ('sum', 'avg', 'max', 'min'):
                vals = [safeNum(r.get(field_key(r, prop))) for r in rows if field_key(r, prop) in r and r.get(field_key(r, prop)) is not None]
                if not vals:
                    return 0 if func in ('sum', 'avg') else None
                if func == 'sum':
                    return sum(vals)
                if func == 'avg':
                    return sum(vals) / len(vals)
                if func == 'max':
                    return max(vals)
                if func == 'min':
                    return min(vals)
            return len(rows)

    return rows


def _find_attr_key(ops: list) -> str | None:
    """从 AST ops 中找 .attr("key") 的 key 名。"""
    for node in ops:
        if type(node).__name__ == "ReturnNode":
            ps = getattr(node, 'projections', None)
            if ps and ps[0] and ps[0] != '*':
                return ps[0]
    return None


def _find_projection(ops: list) -> list | None:
    """在 ops 中找到第一个 ReturnNode 的 projections。"""
    for node in ops:
        if type(node).__name__ == "ReturnNode":
            return getattr(node, 'projections', ['*'])
    return None


def _py_filter(rows: list[dict], conditions: list[dict]) -> list[dict]:
    """Python 侧属性过滤。"""
    out = rows
    for c in conditions:
        prop = c.get('prop', '')
        op = c.get('op', '=')
        val = c.get('value')
        if op == 'exists':
            out = [r for r in out if field_key(r, prop) in r and r[field_key(r, prop)] is not None]
        elif op == '>':
            out = [r for r in out if field_key(r, prop) in r and safeNumCmp(r.get(field_key(r, prop)), val, '>')]
        elif op == '<':
            out = [r for r in out if field_key(r, prop) in r and safeNumCmp(r.get(field_key(r, prop)), val, '<')]
        elif op == '>=':
            out = [r for r in out if field_key(r, prop) in r and safeNumCmp(r.get(field_key(r, prop)), val, '>=')]
        elif op == '<=':
            out = [r for r in out if field_key(r, prop) in r and safeNumCmp(r.get(field_key(r, prop)), val, '<=')]
        else:
            out = [r for r in out if field_key(r, prop) in r and safeStrCmp(r.get(field_key(r, prop)), val, op)]
    return out


def _py_not(rows: list[dict], conditions: list[dict]) -> list[dict]:
    return [row for row in rows if not _py_filter([row], conditions)]


def _py_traverse(rows: list[dict], node) -> list[dict]:
    """Python 侧遍历: 对每行节点，沿关系找下游节点。

    聚合下游节点的 props 到新行列表。
    """
    rel_type = node.rel_type
    out: list[dict] = []
    for row in rows:
        # 从 row 中取 snowflake_id 用于后续遍历
        nid = row.get("_node_id") or row.get("id")
        if not nid:
            continue
        # 遍历需要图查询 — 这里降级走 Cypher，让调用方处理
        pass
    # 返回空让调用方走 Case 3
    return out


def _py_traverse_rel(rows: list[dict], node) -> list[dict]:
    """Python 侧获取关系对象 — 降级走 Cypher。"""
    return rows


def _py_order_by(rows: list[dict], node) -> list[dict]:
    """Python 侧排序。"""
    expr = node.expr.strip() if hasattr(node, 'expr') else ""
    alias = node.alias if hasattr(node, 'alias') else "n0"
    if not expr:
        return rows

    # 解析 "name ASC" / "salary DESC"
    parts = expr.rsplit(None, 1)
    prop = parts[0]
    desc = len(parts) > 1 and parts[1].upper() == "DESC"
    # 去掉可能的 alias 前缀
    if "." in prop:
        prop = prop.split(".", 1)[1]

    try:
        return sorted(rows, key=lambda r: safeNum(r.get(field_key(r, prop))) or 0, reverse=desc)
    except Exception:
        return rows
