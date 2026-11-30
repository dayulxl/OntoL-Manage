# DSL 语言 — 执行逻辑

> 最后更新: 2026-08-12

---

## 一、设计原理：完全参考 jQuery (Sizzle)

**jQuery 使用 Sizzle + CSS 选择器管理 DOM，ontoL DSL 使用 JQ 链式语法 + Cypher 选择 JSON 对象（图节点/边）进行管理。**

### 1.1 核心类比

| 维度 | jQuery (DOM) | ontoL DSL (图) |
|------|-------------|----------------|
| 选择引擎 | Sizzle + CSS 选择器 | Cypher 语法 + JSON 属性匹配 |
| 全局入口 | `$` = 整个 DOM | `$` = 整个副本空间 |
| 操作对象 | HTML DOM 树 | Memgraph 图（节点+边） |
| 底层数据 | DOM 元素属性 | JSON Key-Value |
| 链式原则 | 每步返回 this | 每步返回当前对象 |

### 1.2 解析函数完全抄袭 JQ 原理

| 原则 | 说明 |
|------|------|
| 递归下降解析 | 每个 `$` 子表达式递归调用求值器，无限嵌套 |
| 分发表 (dispatch) | 方法名 → handler 映射，统一分发 |
| 链式返回 this | 每一步返回对象本身，链无限延续 |
| 正则 + 平衡括号 | 引号/括号屏蔽后切分 token，逐个分发 |
| 参数平衡分割 | 按逗号分割参数，括号/引号内不截断 |

核心函数对应：

| DSL 函数 | JQ 对应 | 职责 |
|----------|---------|------|
| `_splitCurrentChain` | tokenizer | 切分 `.method(args)` 链 |
| `_dispatchCurrentMethodAsync` | dispatch table | 方法名 → 执行体 |
| `_evalCurrentNodeAsync` | 递归求值器 | `$.xxx().yyy()` 链式求值 |
| `_split_args_balanced` | 参数平衡分割 | 按逗号分割，括号/引号不截断 |
| `_evalRawArgs` | args 递归求值 | `$` 表达式 arg 递归展开 |

---

## 二、定义

**DSL = 以 `$` 为前缀的链式表达式语言**。`$` = 副本空间全局入口。

```
$.filter("[name=飞机1]")              ← DSL 全局搜索
$.attr("key").contains("v1,v2")       ← DSL 当前对象操作
$n('名称').attr("key") > 60           ← DSL 节点查询
$n(#snowflake_id).attr("key")         ← DSL ID 查询
$e('R_TYPE').attr("*")                ← DSL 边查询
```

**不是 DSL 的语言**（系统支持，但不在本文讨论）：

| 类型 | 示例 | 路由到 |
|------|------|--------|
| 简单表达式 | `key > 60` / `hasProperty:key` / `contains:key,val` | `simple_expr.py` |
| Cypher | `cypher: MATCH (n) RETURN n` | `graph_ops.run_cypher()` |
| 动态函数 | `func:FUNC_NAME` / `{"execution":"..."}` | `func_converter` |
| 符号语言 | `rdfs:`/`owl2:`/`swrl:`/`sh:`/`rule:` | `other_languages/` → converter |

这些语言和 DSL **共用入口**（`lang_classifier.execute()`），由 `classify()` 分流。

---

## 三、DSL 三对象体系

### 3.1 三个标准对象

| 对象 | 来源 | 用途 | 示例 |
|------|------|------|------|
| `reasonObj` | 推理机传入 | 当前节点/边 JSON 操作 | `reasonObj.attr("num").next_n("R_xxx")` |
| `$currentObj` | 链当前值（隐式） | 每步产出自动成为下一步输入 | 无需显式引用 |
| `$` | 副本全局入口 | `$.filter()` 全局搜索副本空间 | `$.filter("[name='飞机1']")` |

### 3.2 使用规则

```
reasonObj.attr("num")              → 取当前对象属性
reasonObj.next_n("R_TRIGGERS")     → 从当前对象遍历下游
$.filter("[name='杀爆弹1']")       → 副本全局搜索
$.filter("[name='xxx']").limit(1).attr("num") > 0  → 全局搜索 + 链式操作
```

- **`$` 只用于全局搜索**：`$.filter("[cond]")` 是 `$` 的唯一入口方法
- **`reasonObj` 用于当前对象**：`reasonObj.attr()` / `reasonObj.has()` / `reasonObj.next_n()` 等
- **`$currentObj` 是隐式的**：链上每步结果自动传递，不显式写出

### 3.3 兼容性

`$.attr("key")` / `$.next_n()` 等旧写法仍然兼容（映射到 `reasonObj`），但 `$.filter()` 始终是全局搜索。

---

## 四、`$` 全局语义

**`$` = 整个副本空间**。`$.filter()` 永远全局搜索副本节点。

```
$.filter("[name=杀爆弹1]").limit(1).attr("num") > 0
  │
  └─ filter → 副本全局搜索 name=杀爆弹1 → [{...}]
     limit  → 取第一条 → {...}
     attr   → 提取 num → 值
     > 0    → 比较 → True/False
```

**`$.` 开头的链**：`$.attr("key")` / `$.next_n()` 等操作当前对象（节点/边的 JSON），不再是全局搜索。

---

## 四、DSL 核心：不断循环的链式 JSON 操作

### 4.1 三种起点

| 符号 | 起点 | 查图 | 返回 |
|------|------|:--:|------|
| `$.` | `$.filter()`→副本全局 / 其余→当前对象 | 视方法 | JSON 对象或列表 |
| `$n(…)` | 图数据库节点 | ✅ `search_nodes` / `get_node` | 单个 JSON 对象或列表 |
| `$e(…)` | 图数据库边 | ✅ Cypher | 边元素 JSON |

### 4.2 每一个函数操作当前 JSON，返回当前 JSON，可以继续往下走

```
$n('容器数据表')         → [{name:"容器数据表", MEDIA_NAME:"含氯盐水", OP_TEMP_MAX:80}]
  .limit(1)              → [{name:"容器数据表", MEDIA_NAME:"含氯盐水", OP_TEMP_MAX:80}]
  .attr("MEDIA_NAME")    → "含氯盐水"
  .contains("氯,盐水")   → True   ← 判断函数，终结点
```

**判断函数是终点**，返回 True/False，不能再链下去：

```
.contains("k1,k2")  → True/False   ← 终点
.has("KEY")         → True/False   ← 终点
>  <  >=  <=  =  !=  → True/False  ← 终点
```

其余方法返回 JSON / 值，可以继续链。

---

## 五、执行机制

DSL 引擎做的事：**先把链切开 → 再 for 循环逐节执行**。

### 5.1 切链

`$.attr("MEDIA_NAME").contains("氯,盐水")` 送到引擎，先切成列表：

```python
_splitCurrentChain(s)
  │
  └─ while pos < len(s):
        match = re.match(r'\.(\w+)\s*[(]', s[pos:])  # 正则匹配 .method(
        inner, idx = _extract_balanced_parens(...)    # 括号平衡取参数
        # arg 含 $ 表达式 → 保留 raw 字符串延迟递归求值
        methods.append((method, args))
        pos = 截断，下一节

  → [('attr', ['MEDIA_NAME']), ('contains', ['氯,盐水'])]
```

### 5.2 逐节执行

切完链后 for 循环逐节跑：

```python
# execute.py _evalCurrentNodeAsync()
cur_val = props    # 起点: 当前节点 JSON
methods = _splitCurrentChain(expr)  # 切链

for method, args in methods:
    cur_val, msg = _dispatchCurrentMethodAsync(method, args, cur_val, root_props, ...)
    if cur_val is False:    # 任何一步返回 False → 阻断
        return False

# 链尾算术: $.attr("num") - 1
if _ARITH_RE matches:
    apply arithmetic with recursive $ evaluation

# 链尾比较: > 0
if cmp_op:
    compare(val, cmp_op, cmp_rhs) → True/False
```

### 5.3 统一模式

```
字符串 ".attr("MEDIA_NAME").contains("氯,盐水")"
  │
  ▼
┌────────────────────────────┐
│ while 循环: 正则切链         │
│   → [(attr,[MEDIA_NAME]),   │
│      (contains,[氯,盐水])]  │
└────────────┬───────────────┘
             │
             ▼
┌────────────────────────────┐
│ for 循环: 逐节执行          │
│   上一步产出 → 当前输入      │
│   .attr("MEDIA_NAME")      │
│     props → "含氯盐水"       │
│   .contains("氯,盐水")       │
│     "含氯盐水" → True        │
│   False → 阻断退出          │
└────────────┬───────────────┘
             │
             ▼
        返回 DSLResult(val, msg)
```

---

## 六、链式方法全集

### 6.1 `$.` 路径

| 方法 | 操作 | 返回 | 可继续 |
|------|------|------|:--:|
| `.filter("[cond]")` | **全局搜索**副本节点（`$`=副本全局） | 节点列表 | ✅ |
| `.attr("key")` | `props.get(key)` | 属性值 | ✅ |
| `.attr("*")` | 返回完整 props | dict | ✅ |
| `.has("key")` | `key in root_props` | True/False | ❌ |
| `.contains("k1,k2")` | `any(kw in str(val))` | True/False | ❌ |
| `.not_()` | 取反标记传给下游，`.not_("[cond]")` 条件排除 | (FLAG, val) / 列表 | ✅ |
| `.count()` | 列表长度 / dict 属性数 | 数字 | ✅ |
| `.sum/avg/max/min("key")` | 聚合运算 | 数字 | ❌ |
| `.set("key", val)` | 写属性到 DB，返回当前对象 | 当前对象 | ✅ |
| `- N` / `+ N` / `* N` / `/ N` | 链尾算术（N=数字或`$`表达式，递归求值） | 数字 | ✅ |

### 6.2 `$n()` / `$e()` 路径

| 方法 | 操作 | 返回 | 可继续 |
|------|------|------|:--:|
| `.attr("key")` / `.attr("*")` | 取属性值 / 全部属性 | 值 / dict | ✅ |
| `.limit(N)` | 截断前 N 条 | 列表 | ✅ |
| `.filter("[cond]")` / `.not_("[cond]")` | 保留 / 排除 | 列表 | ✅ |
| `.next_n("REL")` / `.next_r("REL")` | 沿边找下游 / 关系对象 | JSON / 列表 | ✅ |
| `.prev_n("REL")` / `.prev_r("REL")` | 沿入边找上游 / 入边关系对象（next 反义） | JSON / 列表 | ✅ |
| `.order_by("expr")` | 排序 | 列表 | ✅ |
| `.count()` / `.sum/avg/max/min("p")` | 聚合 | 数字 | ❌ |
| `.distinct("p")` / `.collect("p")` / `.unwind("p")` | 去重/收集/展开 | 列表 | ✅ |
| `.set("key", val)` | 写属性到 DB，返回当前对象 | 当前对象 | ✅ |
| `.contains("k1,k2")` | 检查值是否包含关键词 | True/False | ❌ |
| `.has("KEY")` | 检查第一个结果是否有该属性 | True/False | ❌ |
| `> < >= <= = !=` | 数值/字符串比较 | True/False | ❌ |
| `- N` / `+ N` / `* N` / `/ N` | 链尾算术（N=数字或`$`表达式，递归求值） | 数字 | ✅ |

### 6.3 `.set("key", val)` 写方法

```
$.filter("[name=飞机1]").limit(1).set("num", $.filter("[name=飞机1]").limit(1).attr("num") - 1)
```

- `key` / `val` 支持嵌套 `$` 表达式（递归求值）
- 返回当前对象 → 链不断，可继续 `.attr()` 等
- 同时写 DB（`update_node_props`）和内存

### 6.4 链尾算术

```
$.attr("num") - 1          ← val - 1
$.attr("a") + $.attr("b")  ← 对两个 $ 表达式做加法
```

- RHS 支持数字字面量和 `$` 表达式（递归求值）
- val 必须是数字类型，否则报错
- 算术在比较符之前执行

---

## 七、DSL 返回值三字段规范

每条 DSL 表达式执行后返回 `DSLResult(val, msg)`，对应写入三个字段：

| 属性 | 含义 | 示例 |
|------|------|------|
| `xxx` | 函数（DSL 表达式） | `num > 1` |
| `xxx_msg` | 中文返回值 | `num不大于1，校验不通过` |
| `xxx_val` | 程序运算值 | `false` |

适用属性：

| 作用域 | 函数 | 中文返回值 | 程序运算值 |
|--------|------|------------|------------|
| 节点 | `ontoL_precondition` | `ontoL_precondition_msg` | `ontoL_precondition_val` |
| 节点 | `ontoL_execution` | `ontoL_execution_msg` | `ontoL_execution_val` |
| 边 | `ontoL_condition` | `ontoL_condition_msg` | `ontoL_condition_val` |
| 边 | `ontoL_execution` | `ontoL_execution_msg` | `ontoL_execution_val` |

---

## 八、类型强制

图数据库存储的全部是字符串，取值做比较时自动转换：

| 图里存 | DSL 拿到的 | 
|--------|-----------|
| `"80"` | `80` (int) |
| `"3.14"` | `3.14` (float) |
| `"20#钢"` | `"20#钢"` (str) |

转换在 `utils/compare.py autoNumber()` 中完成。

---

## 九、条件解析

选择器条件 `[name=飞机1]` / `[num>0]` 通过 `utils/parser.py` 解析：

- 支持运算符：`=` `!=` `>` `<` `>=` `<=` `^=` `$=` `*=` `~=`
- 值支持：引号字符串 `"foo"`、数字 `123`、布尔 `true/false`、无引号字面量 `飞机1`
- 仅属性名 `[email]` → has property

---

## 十、AND/OR 组合

AND/OR 不是 DSL 的一部分，由 **拆分+合并层**（`core/splitter.py` + `core/aggregator.py`）负责；只在最外层拆分，不会拆开引号、括号或选择器内的字面量。

```
$.attr("A") > 5 AND $.attr("B") < 10 OR $.attr("C") = 3
        │
  splitter 拆 →  AND组: [$.attr("A")>5, $.attr("B")<10]  |  OR组: [$.attr("C")=3]
        │
  每个原子送 DSL 引擎 → 返回 (True/False)
        │
  aggregator 合并 → (False AND True) OR True → True
```

---

## 十一、宽容执行

属性不存在 / DSL 失败 → 返回 False，不抛异常，不中断整个流程。

---

## 十二、文件速查

| 文件 | 职责 |
|------|------|
| `lang_classifier.py` | 入口 + classify + _DISPATCH 路由 |
| `execute.py` | DSL 引擎: 切链 + 逐节执行 + 图查询 + filter/set/算术 |
| `core/splitter.py` | AND/OR 归一化 + 最外层拆分 |
| `core/aggregator.py` | AND/OR 原子求值协调 + 结果合并 |
| `simple_expr.py` | 简单表达式（hasProperty/contains/key>N）+ 中文语义消息 |
| `utils/parser.py` | 选择器条件解析 [prop=value] |
| `utils/compare.py` | autoNumber / compare / containsCheck |
| `utils/semantic.py` | 链式 DSL 中文语义消息 |
| `other_languages/` | 符号语言（不是 DSL） |
