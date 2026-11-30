# OntoL_languages_dsl 语言规范

## 设计哲学：图上的 jQuery

**jQuery 使用 Sizzle 引擎 + CSS 选择器管理 DOM 元素，ontoL DSL 使用 JQ 链式语法 + Cypher 语法选择 JSON 对象（图节点/边）进行管理，并扩展了图数据专用方法。**

OntoL_languages_dsl 是 **图数据库的 jQuery**，设计思想直接对标 jQuery 对 DOM 的操作模式。

### 核心类比：操作 DOM，操作图

| 维度 | jQuery (DOM) | ontoL DSL (图) |
|------|-------------|----------------|
| **选择引擎** | Sizzle + CSS 选择器 | Cypher 语法 + JSON 属性匹配 |
| **操作对象** | HTML DOM 树 | Memgraph 图（节点+边） |
| **底层数据模型** | DOM 元素属性 | JSON Key-Value |
| **当前对象** | `$(this)` | `$.` |
| **查询入口** | `$('.active')` | `$n('#690')` / `$e(R_TRIGGERS)` |
| **链式方法** | `.find().filter().attr()` | `.next_n().filter().attr()` |
| **底层翻译** | jQuery → 浏览器 DOM API | DSL → Cypher → Memgraph |

### 执行管道

```
表达字符串
  │
  ▼
core.aggregator.asyncEvaluate() ← ① 拆词：splitter.normalize() → 按 AND/OR 递归拆分
  │
  ▼
lang_classifier._executeAtom() ← ② 协调：classify → 路由到单语法求值器
  ├─ "simple"       → simple_expr.evaluate()      (单条属性比较)
  └─ "dsl_chained"  → _evalCurrentNodeSync()      ($ 链式，同步)
  │
  ▼
True/False               ← ③ 合并：OR 短路真 / AND 短路假

所有方法操作 JSON 对象 → 返回 JSON → 下一步继续。
链上任何一步返回 False → 函数阻断。
```


## 语言定义

OntoL_languages_dsl 是 OntoL 平台的**链式查询语言**。

### 三条核心约定

| # | 约定 | 说明 |
|---|------|------|
| 1 | **链式语言** | jQuery 风格，`$n(name).filter([prop>N]).attr(key)` 一条链写完。 |
| 2 | **每次查询图数据库** | 每条 DSL 链翻译为 Cypher → Memgraph → 返回结果。无缓存、无内存映射。 |
| 3 | **返回对象本身** | 结果直接是 Memgraph 的 JSON 对象，`{name, props, labels, id}`。 |

### 引号规范（强制）

| 场景 | 规则 | 示例 |
|------|------|------|
| DSL 表达式 | **不用引号**，空格分隔 | `$.attr(weight) > 700`, `$n(Person)`, `[name=Alice]` |
| JSON 字典 | **保留标准 JSON 引号** | `{"name": "order_001", "amount": 1500}` |
| 选择器 `[…]` 内 | 数字自动识别，字符串无需引号 | `[age>18]` → 18(int), `[name=Alice]` → "Alice"(str) |

### 语言识别

表达式中出现 `$n` / `$e` 符号即识别为本语言（系统 9 种语言中的默认语言）。

### 符号约定

| 符号 | 类型 | 返回 | 说明 |
|------|------|------|------|
| `$n` | 节点管理器 | JSON 对象数组 | 查询内存图节点 |
| `$e` | 边管理器 | JSON 对象数组 | 查询内存图边 |
| `$` | 当前节点引用 | 单个 JSON 对象 | 推理机传入的当前节点 |

### 执行模型：实时查图，无缓存

每条 DSL 链执行时**直接查询 Memgraph 图数据库**，不经过任何缓存层。

```
DSL 字符串 "$n(\"#690\").attr(\"weight\") > 700"
  → execute.py 解析 → AST 构建 → graph_ops 查询 Memgraph → 返回属性值
  → _auto_number 类型转换 → _compare 数值比较 → True/False
```

**关键原则**：
- **不生成 Cypher 字符串**：直接走 `graph_ops.get_node()` / `search_nodes()`，Python 侧做过滤/比较，性能更高
- **不走缓存**：图数据库即运行时状态，每次查询拿最新数据
- **不用 `.execute()`**：推理机的 `execute()` 入口自动解析+执行，`.execute()` 链式方法仅用于独立调试

### 类型强制：纯数字字符串 → 数字（强制）

**图数据库存储的值全部是字符串**。取值做比较运算时，必须自动将纯数字字符串转为 `int` 或 `float`。

| 输入值 | 转换结果 | 说明 |
|--------|----------|------|
| `"740"` | `740` (int) | 正整数 |
| `"-500"` | `-500` (int) | 负整数 |
| `"3.14"` | `3.14` (float) | 正浮点 |
| `"-3.5"` | `-3.5` (float) | 负浮点 |
| `"1e-3"` | `0.001` (float) | 科学计数法 |
| `"20#钢"` | `"20#钢"` (str) | 含非数字字符，保持字符串 |
| `""` | `""` (str) | 空字符串不变 |

**转换时机**：取值时转换，不是存储时转换。

- `graph_ops._auto_props()` — 所有图查询返回 props 出口统一转换
- `execute._auto_number()` — DSL 表达式中 `.attr("key")` 取属性值后转换
- `execute._compare()` — 比较前用 `float()` 兜底，防止转换遗漏

示例：
```python
# 节点 #690 的 weight 属性在图中存为字符串 "740"
$n("#690").attr("weight")         # → 740 (int)，不是 "740"
$n("#690").attr("weight") > 700   # → True，不是报错
```

## 一、全局入口与核心符号

| 符号 | 语法 | 返回 | 说明 |
|------|------|------|------|
| `$n` | 节点管理器 | — | 查询/创建节点 |
| `$e` | 边管理器 | — | 查询关系边 |
| `$.` | 当前节点引用 | — | 操作当前节点；仅 `$.filter(...)` 可作为无当前对象的全局入口 |
| `$()` | 全量节点入口 | — | 过滤全部节点，无需当前节点 |
| `$r(...)` | 关系别名 | — | 同 `$e`，查询边 |
| `$n(name)` | 名字选择 | 对象数组 | 匹配所有该名称的节点 |
| `$n(#ID)` | snowflake_id 选择 | **单个对象** | `n.snowflake_id=123`，精确单条 |
| `$n(#101,#102)` | 多 snowflake_id 选择 | 对象数组 | `n.snowflake_id IN [...]` |
| `$n([prop=v])` | 属性选择 | 对象数组 | 按属性精确匹配 |
| `$n(<Label>)` | 创建节点 | dict | 创建指定名字的空节点 |
| `$n(<Label>, {"k":v})` | 创建带属性节点 | dict | 创建并初始化属性（JSON 格式） |
| `$e(*)` | 所有边 | 对象数组 | 匹配所有关系边 |
| `$e(R_CONTAINS)` | 按类型查边 | 对象数组 | 匹配指定类型的关系边 |
| `$e(#ID)` | 按 snowflake_id 查边 | **单个对象** | `e.snowflake_id=123`，精确单条 |
| `$e([prop=v])` | 按属性查边 | 对象数组 | 按边属性匹配 |

### 当前对象校验（强制）

除 `$.filter(...)` 外，`$` 引用和简单表达式（不含 `$`）都**必须有当前对象上下文**，否则返回 `val=False, msg=没有当前对象`。

| 表达式 | 需要当前对象 | 无对象时 |
|--------|:--:|------|
| `$.attr(key) > N` | ✅ | `没有当前对象` |
| `$.attr(key).contains(v1,v2)` | ✅ | `没有当前对象` |
| `$.has(key)` | ✅ | `没有当前对象` |
| `$.filter([prop=v])` | ❌ | 在当前副本空间全局过滤节点 |
| `$n(#ID).attr(key)` | ❌ | 直接查图 |
| `$n(name).filter(...)` | ❌ | 直接查图 |
| `$e(R_TYPE).attr(*)` | ❌ | 直接查图 |

## 一点五、返回值规范（强制）

所有表达式执行返回 `(val, msg)` 元组：

| 字段 | 类型 | 说明 |
|------|------|------|
| `val` | Any | 表达式执行结果：True/False/数字/字符串/None |
| `msg` | str | **自然语义输出**：中文描述，字段 code 自动查本体表转中文名，操作符转中文，结果转 `成立/未成立` |

**操作符中文映射**：

| 符号 | 中文 |
|------|------|
| `>` | 大于 |
| `<` | 小于 |
| `>=` | 大于等于 |
| `<=` | 小于等于 |
| `=` | 等于 |
| `!=` | 不同于 |

**msg 示例**：

| 表达式 | 实际值 | msg |
|--------|--------|-----|
| `weight > 700` | 740 | `属性 重量(740) 大于 700 → 成立` |
| `weight > 700` | 500 | `属性 重量(500) 大于 700 → 未成立` |
| `$.attr(weight)` | 740 | `当前节点 的属性 重量 为 740` |
| `$.attr(score) >= 80` | 85 | `当前节点 的属性 分数(85) 大于等于 80 → 成立` |
| `status = done` | done | `属性 状态(done) 等于 done → 成立` |
| `$.has("email")` | 有 | `$.has(email) → 属性 电子邮件 存在` |
| `$.has("email")` | 无 | `$.has(email) → 属性 电子邮件 缺失` |
| `$.attr("medium_name").contains("氯,盐水")` | 盐水 | `$.attr(medium_name) → 介质名称(盐水) → $.contains(氯/盐水) → 命中` |
| `$.attr("medium_name").contains("镁,铜")` | 盐水 | `$.attr(medium_name) → 介质名称(盐水) → $.contains(镁/铜) → 未命中` |
| `$.has("email")` | 有 | `$.has(email) → 属性 电子邮件 存在` |
| `$.count()` | 3 | `当前节点 有 3 个属性` |

## 二、选择器语法

### 2.1 属性匹配运算符

| 运算符 | 语法 | Cypher 编译 |
|--------|------|-------------|
| `=` | `$n('[name="Alice"]')` | `n.name = 'Alice'` |
| `^=` | `$n('[name^="Al"]')` | `n.name STARTS WITH 'Al'` |
| `$=` | `$n('[name$="ce"]')` | `n.name ENDS WITH 'ce'` |
| `*=` | `$n('[name*="li"]')` | `n.name CONTAINS 'li'` |
| `~=` | `$n('[skills~="Py"]')` | `'Py' IN n.skills` |
| 仅属性名 | `$n('[email]')` | `n.email IS NOT NULL` |

### 2.2 组合选择

```python
# 多属性 AND
$n([name=Alice][age=30])

# 名字 + 属性
$n(Person[name^=A][active=true])
```

## 三、API 速查

### 3.1 过滤与遍历

| 方法 | 说明 | 示例 |
|------|------|------|
| `.filter([cond])` | 保留满足条件的 | `.filter([age>18])` |
| `.not_([cond])` | 排除满足条件的（精确匹配） | `.not_([type=test])` |
| `.not_()` | **无参取反** — 传给下个 contains/has 取反 | `.not_().contains("禁用值")` |
| `.next_n(REL)` | 沿边→下一级节点 | `.next_n(WORKS_AT)` |
| `.next_n(REL, {k:v})` | 带属性的关系遍历 | `.next_n(R_TRIGGERS, {"ontoL_confidence":0.8})` |
| `.next_r(REL)` | 沿边→关系对象 | `.next_r(WORKS_AT)` |
| `.next_n(*)` | 不限关系类型遍历 | `.next_n(*)` |
| `.prev_n(REL)` | 沿**入边**→上一级节点（next_n 反义） | `.prev_n(WORKS_AT)` |
| `.prev_r(REL)` | 沿**入边**→关系对象（next_r 反义） | `.prev_r(WORKS_AT)` |
| `.prev_n(*)` | 不限类型沿入边找上游 | `.prev_n(*)` |

### 3.2 图写入

| 方法 | 图语义 | 说明 |
|------|--------|------|
| `$n(<Label>,{props})` | CREATE | 创建新节点 |
| `.remove()` | DETACH DELETE | 删除节点及关联关系和边 |
| `.detach()` | DELETE r | 只断边，节点属性保留 |
| `.empty()` | SET n = {} | 清空属性，节点保留 |

### 3.3 属性读写

```python
$n(Person).attr(name)
$n(Person).attr(*)
$(#123).attr(name, Alice)
```

### 3.4 当前节点检查（precondition / func 用）

`$.` 代表当前节点 JSON 对象，链式方法操作 JSON → 返回 JSON → 下一步继续。任何一步返回 `False` → 函数阻断。

| 语法 | 说明 | 示例 |
|------|------|------|
| `$.has("key")` | **仅查属性是否存在**（key 在不在节点 JSON 里） | `$.has("email")` |
| `$.attr("key").contains("v1,v2,...")` | **仅查属性值包含**任一关键词（逗号分隔 OR） | `$.attr("medium_name").contains("氯,盐水,海水")` |
| `$.attr("key") > N` | 属性值大于 N | `$.attr("OP_TEMP_MAX") > 60` |
| `$.attr("key") < N` | 属性值小于 N | `$.attr("cost") < 1000` |
| `$.attr("key") = val` | 属性值等于 val | `$.attr("status") = "running"` |

#### `.not_()` — 无参取反（仅作用于 contains / has）

`$.not_()` 后跟 `contains("...")` 或 `has("...")` 时，**反向**其布尔结果：

| 语法 | 说明 | 示例 |
|------|------|------|
| `$.not_().contains("v1,v2")` | 属性值**不包含**任一关键词 | `$.attr("MATERIAL_SHELL").not_().contains("S30408,S31603")` |
| `$.not_().has("key")` | 属性**不存在**才通过 | `$.not_().has("deprecated_field")` |

> **无参** `$.not_()` = 反向标记。**有参** `$.not_([prop=val])` = 精确匹配排除（操作 dict 列表）。
> `has()` 只查属性名存不存在。`contains()` 只查属性值里有没有关键词。职责不同。

支持 AND / OR 组合（空格包围，AND 优先级高于 OR）：

```
$.attr("medium_name").contains("氯,Cl⁻,盐水,海水") AND $.attr("OP_TEMP_MAX") > 60
```

分隔符只认纯大写 ` AND ` / ` OR ` 和纯小写 ` and ` / ` or `，混合大小写（And/aNd）不识别。

### 3.5 聚合

| 方法 | Cypher |
|------|--------|
| `.count()` | `count(*)` |
| `.sum(p)` | `sum()` |
| `.avg(p)` | `avg()` |
| `.max(p)` | `max()` |
| `.min(p)` | `min()` |

### 3.6 结果控制

| 方法 | 说明 |
|------|------|
| `.limit(n)` | LIMIT n |
| `.order_by("expr")` | ORDER BY |
| `.distinct("prop")` | RETURN DISTINCT |
| `.collect("prop")` | collect() 为列表 |
| `.unwind("prop")` | UNWIND 展开列表 |
| `.to_cypher()` | 编译为 Cypher 字符串（预览） |
| `.execute()` | 编译 → 执行 → 返回 list[dict] |

## 四、Python 逻辑集成

OntoL_languages_dsl 的 AST 是普通 Python 对象，可以自由使用 Python 控制流动态构建：

```python
# 条件分支
q = $n("Person")
if age_filter:
    q = q.filter(f'[age>{age_filter}]')
q = q.attr("name").order_by("name ASC")

# 循环构建
q = $n("Employee")
for cond in conditions:
    q = q.filter(cond)

# 函数封装
def search(dept=None, limit=None):
    q = $n("Employee")
    if dept: q = q.filter(f'[department="{dept}"]')
    q = q.attr("name", "salary").order_by("salary DESC")
    if limit: q = q.limit(limit)
    return q
```

## 五、实现骨架

```
lang_classifier.execute()   ← 统一入口：拆词 + 协调 + 合并
  │
  ├─ normalize()             纯小写 and/or → 大写 AND/OR
  ├─ 按 OR 递归拆分           任一 True → 整体 True（短路）
  ├─ 按 AND 递归拆分          全 True → 整体 True（短路）
  └─ _dispatchAtom()         classify → 路由
       ├─ "simple"      → simple_expr.evaluate()
       └─ "dsl_chained" → _evalCurrentNodeSync()
            ├─ _splitCurrentChain()        切分 .method1().method2()...
            └─ _dispatchCurrentMethod()    分发 att/contains/has/filter/...
```

详见 [ARCHITECTURE.md](ARCHITECTURE.md) 获取完整开发约束。
