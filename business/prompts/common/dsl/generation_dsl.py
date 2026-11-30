"""DSL 语法规范提示词 — chat_agent / upload 管道 共享

从 business/ontoL_languages_dsl/README.md 提取的 DSL 语法速查。
供 LLM 在写 ontoL_precondition / ontoL_condition / ontoL_execution 时参考。

维护规则（强制）：当 DSL 语法发生变更（新增方法/修改选择器/改返回值规范/改运算符等），
必须同步更新本文件的 ONTOLOGY_DSL_SPEC 内容。DSL 改了这里没改 = LLM 拿到的语法是过期的。

使用方式:
    from business.prompts import ONTOLOGY_DSL_SPEC
    system_prompt += ONTOLOGY_DSL_SPEC
"""

ONTOLOGY_DSL_SPEC = """# OntoL_languages_dsl 语法速查

## 核心约定

| # | 约定 | 说明 |
|---|------|------|
| 1 | **链式语言** | jQuery 风格，`$n(name).filter([prop>N]).attr(key)` 一条链写完 |
| 2 | **每次查询图数据库** | 每条 DSL 翻译为 Cypher → Memgraph → 返回结果，无缓存 |
| 3 | **系统 DSL 字段只能写一行** | 不换行、不加 `.execute()`（推理机自动执行） |

## 引号规范（强制）

| 场景 | 规则 | 示例 |
|------|------|------|
| DSL 表达式 | **不用引号**，空格分隔 | `$.attr(weight) > 700`, `$n(Person)`, `[name=Alice]` |
| JSON 字典 | **保留标准 JSON 引号** | `{"name": "order_001", "amount": 1500}` |
| 选择器 `[...]` 内 | 数字自动识别，字符串无需引号 | `[age>18]` → 18(int), `[name=Alice]` → "Alice"(str) |

## 符号约定

| 符号 | 说明 | 返回 |
|------|------|------|
| `$n` | 节点管理器 | JSON 对象数组 |
| `$e` / `$r` | 边管理器 | JSON 对象数组 |
| `$` | 当前节点引用 | 单个 JSON 对象（必须有上下文） |
| `$()` | 全量节点入口 | 过滤全部节点，无需上下文 |

## 选择器

| 语法 | 说明 |
|------|------|
| `$n(Person)` | 按标签查节点 |
| `$n(#ID)` | 按 snowflake_id 查 → **单个对象** |
| `$n(#101,#102)` | 多 snowflake_id 查 |
| `$n([name=Alice])` | 按属性精确匹配 |
| `$n([age>18])` | 比较运算符: `=` `!=` `>` `<` `>=` `<=` |
| `$n([name^=Al])` | 开头匹配 `STARTS WITH` |
| `$n([name$=ce])` | 结尾匹配 `ENDS WITH` |
| `$n([desc*=氯])` | 包含子串 `CONTAINS` |
| `$n([tags~=Python])` | 列表包含 `IN` |
| `$n([email])` | 属性存在 `IS NOT NULL` |
| `$n(Person[name^=A][active=true])` | 组合 AND |
| `$n(<Label>)` | 创建空节点 |
| `$n(<Label>, {"k":v})` | 创建带属性节点（属性用 JSON 双引号） |

## 边查询

| 语法 | 说明 |
|------|------|
| `$e(*)` | 所有边 |
| `$e(R_CONTAINS)` | 按边类型查 |
| `$e(#ID)` | 按边 snowflake_id 查 → **单个对象** |
| `$e([confidence>0.8])` | 按边属性查 |

## 链式方法

### 过滤与遍历

| 方法 | 说明 |
|------|------|
| `.filter([cond])` | 保留满足条件的 |
| `.not_([cond])` | 排除满足条件的 |
| `.next_n(REL)` | 沿边找下一级节点 |
| `.next_n(REL, {k:v})` | 带边属性遍历 |
| `.next_n(*)` | 不限关系类型，沿所有边遍历 |
| `.next_r(REL)` | 获取边对象本身 |

### 聚合

| 方法 | 说明 |
|------|------|
| `.count()` | 计数 |
| `.sum(p)` | 求和 |
| `.avg(p)` | 平均值 |
| `.max(p)` | 最大值 |
| `.min(p)` | 最小值 |

### 结果控制

| 方法 | 说明 |
|------|------|
| `.limit(n)` | LIMIT n |
| `.order_by(field DESC)` | 排序 |
| `.distinct(prop)` | 去重 |
| `.collect(prop)` | 收集为列表 |
| `.unwind(prop)` | 展开列表 |

### 图写入

| 语法 | 说明 |
|------|------|
| `$n(<Label>, {props})` | 创建节点 |
| `.remove()` | DETACH DELETE 节点+边 |
| `.detach()` | 只断边，保留节点属性 |
| `.empty()` | 清空属性，保留节点 |

### 属性读写

| 语法 | 说明 |
|------|------|
| `$.attr(key)` | 读取当前节点属性（纯数字字符串自动转 int/float） |
| `$.attr(*)` | 读取全部属性 |
| `$.attr(key, val)` | 设置当前节点属性 |

## 当前节点检查（ontoL_precondition/ontoL_execution 专用）

| 语法 | 说明 | 示例 |
|------|------|------|
| `$.has("key")` | **仅查属性是否存在**（key 在不在节点 JSON 里） | `$.has("email")` |
| `$.attr("key").contains("v1,v2,...")` | **仅查属性值包含**任一关键词（逗号分隔 OR） | `$.attr("medium_name").contains("氯,盐水,海水")` |
| `$.attr("key") > N` | 属性值大于 N | `$.attr("OP_TEMP_MAX") > 60` |
| `$.attr("key") < N` | 属性值小于 N | `$.attr("cost") < 1000` |
| `$.attr("key") = val` | 属性值等于 | `$.attr("status") = "running"` |

### `.not_()` — 无参取反（仅作用于 contains / has）

`$.not_()` 后跟 `contains("...")` 或 `has("...")` 时，**反向**其布尔结果：

| 语法 | 说明 | 示例 |
|------|------|------|
| `$.not_().contains("v1,v2")` | 属性值**不包含**任一关键词（反向 contains） | `$.attr("MATERIAL_SHELL").not_().contains("S30408,S31603")` |
| `$.not_().has("key")` | 属性**不存在**才通过（反向 has） | `$.not_().has("deprecated_field")` |

> **无参** `$.not_()` = 反向标记，传给下个方法取反。**有参** `$.not_([prop=val])` = 精确匹配排除（另一种用法，操作 dict 列表）。
> `has()` 只查属性名存不存在。`contains()` 只查属性值里有没有关键词。两者职责不同，不混用。

支持 AND / OR 组合（优先级 AND > OR）：
```
$.attr("medium_name").contains("氯,Cl⁻,盐水,海水") AND $.attr("OP_TEMP_MAX") > 60
```

## 当前对象校验（强制）

| 表达式 | 需要当前对象 | 无对象时 |
|--------|:--:|------|
| `$.attr(key) > N` | ✅ | `没有当前对象` |
| `$.has(key)` | ✅ | `没有当前对象` |
| `$n(#ID).attr(key)` | ❌ | 直接查图 |
| `$n(name).filter(...)` | ❌ | 直接查图 |

## 返回值规范

所有表达式返回 `(val, msg)`：`val`=True/False/数值/None，`msg`=中文自然语义。

操作符中文映射: `>` 大于, `<` 小于, `>=` 大于等于, `<=` 小于等于, `=` 等于, `!=` 不同于

| 表达式 | 实际值 | msg |
|--------|--------|-----|
| `weight > 700` | 740 | `属性 重量(740) 大于 700 → 成立` |
| `$.attr(medium_name).contains("氯,盐水")` | 盐水 | `$.attr(medium_name) → 介质名称(盐水) → $.contains(氯/盐水) → 命中` |
| `hasProperty:email` | 有 | `属性 电子邮件 存在` |

## 10 种关系类型（不可自创）

```
R_CONTAINS(包含)  R_TRIGGERS(触发)  R_GOVERNS(约束)  R_RAISES(引发)  R_INSTANTIATES(实例化)
R_CALLS(调用)     R_DEPENDS_ON(依赖)
R_GENERATES(生成)  R_PRODUCES(产生)  R_VERIFIED_BY(验证)
```

## 推理执行规则

所有边统一参与推理，不区分边类型。边上写了 DSL（ontoL_condition/ontoL_execution）则调用 DSL 翻译器求值，没写则只遍历。

## `→` 符号说明（强制）

**DSL 表达式禁止使用 `→`**，它不属于 DSL 语法，不能出现在 ontoL_precondition / ontoL_condition / ontoL_execution / 任何 DSL 表达式里。

在本体语义中，`→` 表示图上的一条边关系方向：`起点属性组合 → 终点属性组合` = 从当前节点沿边到下游节点的条件判断链路。边上绑定了 ontoL_condition（校验条件）和 ontoL_execution（产出结果），边本身由 `ontoL_validationType`（Strong/Weak）控制阻断行为。

**写法转换规则**：

| 本体描述（用 `→`） | DSL 表达式（不用 `→`） |
|----------|-----------|
| `A + B → C` | `$.attr("A").contains("x") AND $.attr("B") > N` — ontoL_precondition 校验当前节点属性 A 和 B |
| `C → 满足/不满足` | `$.attr("C").not_().contains("禁用值")` — func 返回 True/False |
| `→` 两端是不同节点 | 当前节点的 ontoL_precondition/ontoL_execution 只操作当前节点属性 `$.attr("key")`，不跨节点 |

**示例**：

```
# 本体: MEDIA_NAME + OP_TEMP_MAX → MATERIAL_SHELL
# → DSL:
$.attr("MEDIA_NAME").contains("氯,Cl,盐水") AND $.attr("OP_TEMP_MAX") > 60

# 本体: MATERIAL_SHELL → 满足(PASS) | 不满足(FAIL)
# → DSL:
$.attr("MATERIAL_SHELL").not_().contains("S30408,S31603")
```

## 常见写法模板

```
# 筛选: 工资>1w的RD部门员工，降序前10
$n(Employee).filter([dept=RD]).filter([salary>10000]).attr(*).order_by(salary DESC).limit(10)

# 按 snowflake_id 查单个节点属性
$n(#690).attr(weight)

# 全量节点过滤
$().filter([ont_type=M_ENTITY]).filter([temperature>100]).attr(*)

# 遍历: 场景→包含→步骤→触发→下一步
$n(#scene_001).next_n(R_CONTAINS).next_n(R_TRIGGERS).attr(name)

# 不限关系类型遍历
$n(#start).next_n(*).attr(name)

# 遍历+过滤: 管辖下工资>1w
$n(#manager).next_n(R_GOVERNS).filter([salary>10000]).attr(*)

# 统计: 温度>100的传感器数
$n(Sensor).filter([temperature>100]).count()

# 聚合: 部门员工平均薪资
$n(Employee).filter([dept=RD]).avg(salary)

# 创建节点（属性用 JSON 格式，key 和字符串值必须加引号）
$n(<Order>, {"name": "order_001", "status": "pending", "amount": 1500})

# ontoL_precondition（一行简单表达式）
$.attr(temperature) > 100
hasProperty:email
$n(Sensor).filter([temperature>100]).attr(*)     # 空返回=条件不满足=阻断

# func（一行）
$.attr(MATERIAL_SHELL, 双相钢)

# 关系别名
$r(R_CONTAINS).filter([required=true]).count()
```

## 类型强制：纯数字字符串 → 数字

`"740"`→740, `"3.14"`→3.14, `"-500"`→-500, `"20#钢"`→保持字符串。取值时自动转换。

## 条件句拆分规范（强制）

当自然语言中出现条件判断句式时，**必须拆分为边 ontoL_condition + 节点 ontoL_precondition 两级**，不可写在一起。

**触发关键词**：`若...则` / `如果...那么` / `假设...就` / `当...时` / `一旦...就`

**拆分规则**：

| 部分 | 对应图元素 | DSL 位置 | 作用 |
|------|-----------|---------|------|
| 条件子句（若/如果/假设） | 边（关系） | 边的 `ontoL_condition` | 门控——条件不满足时不触发后续推理 |
| 结果子句（则/那么/就） | 节点（M_RULE / M_QUALITY） | 节点的 `ontoL_precondition` | 校验——检查当前节点是否合规 |

**示例**：

原文：*若介质名称含氯且操作温度 ≥ 60℃，则筒体材质禁止选用普通奥氏体不锈钢*

```
# 边 ontoL_condition（条件门控）— 写在 QUALITY → RULE 的边上
$n(#上游节点ID).attr("MEDIA_NAME").contains("Cl,Cl⁻,氯,盐水,海水") AND $n(#上游节点ID).attr("OP_TEMP_MAX") >= 60

# 节点 ontoL_precondition（结果校验）— 写在 M_RULE 节点上
$.attr("MATERIAL_SHELL").not_().contains("S30408,S31603")
```

> 条件不满足 → 边 ontoL_condition 返回 false → 推理链在此处阻断，不会走到下游节点。
> 条件满足 → 继续走到节点 → 节点 ontoL_precondition 校验结果 → True 通过 / False 阻断。

## 输出规则

1. 用 DSL 不用 Cypher（除非明确要求 `cypher:` 前缀）
2. 查节点用 `$n` 或 `$()`，查边用 `$e` 或 `$r`，当前节点用 `$`
3. 关系类型从 10 种 R_* 选，不自创
4. 推理机调用 DSL 拿结果 → 根据结果修改数据状态或跳过
5. DSL 表达式不用引号；JSON 属性字典用标准双引号
6. `ontoL_precondition`、`ontoL_condition` 和 `ontoL_execution` 只能写**一行简单表达式**，不换行、不加 `.execute()`
7. 不编造不存在的方法
"""
