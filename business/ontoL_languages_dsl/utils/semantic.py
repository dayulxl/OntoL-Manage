"""DSL 自然语义消息生成 — 表达式 → 中文描述。"""
import re
from typing import Any

from .compare import fieldName as _fieldName, valDesc as _valDesc, opName as _opName, nodeName as _getNodeName

# 提取 ID
_ID_RE = re.compile(r'#(\d+)')
# 提取 .attr(key)
_ATTR_RE = re.compile(r'\.attr\(\s*["\'](\w+)["\']\s*\)')
# 提取 $n('name') / $n("name") 中的名字
_N_NAME_RE = re.compile(r'\$n\(\s*["\']([^"\']+)["\']\s*\)')
# 提取 .contains("k1,k2") 的关键词
_CONTAINS_RE = re.compile(r'\.contains\(\s*["\']([^"\']+)["\']\s*\)')
# 提取 .has("KEY") 的关键词
_HAS_RE = re.compile(r'\.has\(\s*["\'](\w+)["\']\s*\)')
# 提取 $n/$e/$r 中的关系类型名
_REL_TYPE_RE = re.compile(r'\$[er]\(\s*["\']?(\w[\w.]*)["\']?\s*\)')


async def _dslMsg(chain_str: str, cmp_op: str | None, cmp_rhs: Any, val: Any,
                  copy_props: dict | None = None, actual_val: Any = None) -> str:
    """DSL 链式表达式 → 中文语义描述。"""
    # ── 主语 ──
    ids = _ID_RE.findall(chain_str)
    if ids:
        subj = await _getNodeName(int(ids[0]))
    elif chain_str.startswith("$."):
        subj = "自身"
    elif chain_str.startswith("$e(") or chain_str.startswith("$r("):
        m = _REL_TYPE_RE.match(chain_str)
        subj = f"关系 {m.group(1)}" if m else "关系"
    elif chain_str.startswith("$n("):
        m = _N_NAME_RE.search(chain_str)
        subj = m.group(1) if m else "节点"
    else:
        subj = "属性"

    # ── 属性 key ──
    key = ""
    m = _ATTR_RE.search(chain_str)
    if m:
        key = m.group(1)

    actual_str = str(actual_val) if actual_val is not None else ""

    # ── .contains("k1,k2") ──
    cm = _CONTAINS_RE.search(chain_str)
    if cm and key:
        fn = _fieldName(key)
        kw_str = cm.group(1)
        val_info = f"({actual_str})" if actual_str else ""
        if val:
            return f"{subj}的{fn}{val_info}包含[{kw_str}] → 命中"
        return f"{subj}的{fn}{val_info}不含[{kw_str}] → 未命中"

    # ── .has("KEY") ──
    hm = _HAS_RE.search(chain_str)
    if hm and key:
        fn = _fieldName(key)
        if val:
            return f"{subj}的{fn}存在 → 成立"
        return f"{subj}的{fn}缺失 → 未成立"

    rd = _valDesc(val) if isinstance(val, bool) else str(val)

    # ── 比较符 ──
    if cmp_op is not None and key:
        fn = _fieldName(key)
        on = _opName(cmp_op)
        if val:
            return f"{fn}{on}{cmp_rhs}，校验通过"
        return f"{fn}不{on}{cmp_rhs}，校验不通过"

    # ── 只有 attr ──
    if key:
        fn = _fieldName(key)
        return f"{subj}的{fn}为{actual_str}"

    return f"{subj}的查询结果"


async def _simpleMsg(expr: str, copy_props: dict, val: Any) -> str:
    """单一原子简单表达式 → 中文语义描述。复合逻辑由 core.aggregator 处理。"""

    # hasProperty:key
    if m := re.match(r'^hasProperty:(\w+)$', expr):
        key = m.group(1)
        fn = _fieldName(key)
        if val:
            return f"属性 {fn} 存在"
        return f"属性 {fn} 缺失"

    # contains:key,val1,val2,...
    if m := re.match(r'^contains:(\w+),(.+)$', expr):
        key = m.group(1)
        keywords = [kw.strip() for kw in m.group(2).split(",") if kw.strip()]
        fn = _fieldName(key)
        kw_str = "/".join(keywords)
        if val:
            return f"属性 {fn} 包含任一关键词 [{kw_str}] → 是"
        return f"属性 {fn} 不包含关键词 [{kw_str}] → 否"

    # key op rhs
    if m := re.match(r'^(\w+)\s*(!=|>=|<=|>|<|=)\s*(.+)$', expr):
        key = m.group(1)
        op = m.group(2)
        rhs = m.group(3).strip()
        actual = copy_props.get(key)
        fn = _fieldName(key)
        act = str(actual) if actual is not None else "无"
        on = _opName(op)
        rd = _valDesc(val) if isinstance(val, bool) else str(val)
        return f"属性 {fn}({act}) {on} {rhs} → {rd}"

    return "OK"


async def _starMsg(subj: str, val: Any) -> str:
    """$.attr(*) / $.count() → 中文语义。"""
    if isinstance(val, dict):
        return f"{subj} 的全部属性: {len(val)} 个字段"
    if isinstance(val, int):
        return f"{subj} 有 {val} 个属性"
    return str(val)
