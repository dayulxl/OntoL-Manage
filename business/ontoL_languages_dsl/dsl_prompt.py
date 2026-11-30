"""
OntoL_languages_dsl 大模型提示词
==============================
注入 LLM 上下文，让大模型能根据业务需求写 DSL 表达式。
只教关键语法，覆盖 80% 场景。

用法:
    from business.ontoL_languages_dsl.dsl_prompt import (
        build_dsl_prompt, build_dsl_prompt_with_node
    )

    # 纯语法参考（不需要当前节点上下文时）
    prompt = build_dsl_prompt()

    # 带当前节点上下文 — 业务模块调用时必须传节点 JSON
    prompt = build_dsl_prompt_with_node({
        "id": 12345,
        "label": "Order",
        "properties": {"name":"订单_001","status":"pending","amount":1500}
    })
"""

import json


def build_dsl_prompt() -> str:
    """构建 DSL 语法提示词（精简关键版，不含节点上下文）。"""
    return _PROMPT


def build_dsl_prompt_with_node(node: dict) -> str:
    """构建带当前节点上下文的 DSL 提示词。

    业务模块调用时必须传入当前节点的 JSON 描述，这样 LLM 才知道：
    - 当前节点有哪些属性可以读写
    - 各属性的当前值是什么
    - `$` 具体指代哪个节点

    Args:
        node: 当前节点 JSON
            {
                "id": 12345,                        # 节点 snowflake_id
                "label": "Order",                   # 节点标签
                "properties": {                     # 节点全部属性
                    "name": "订单_001",
                    "status": "pending",
                    "amount": 1500,
                    ...
                }
            }

    Returns:
        完整提示词 = 当前节点上下文 + DSL 语法参考
    """
    node_id = node.get("id", "?")
    label = node.get("label", "?")
    props = node.get("properties", {})

    prop_lines = "\n".join(f"  {k}: {json.dumps(v, ensure_ascii=False)}" for k, v in props.items())
    prop_names = ", ".join(props.keys())

    node_ctx = f"""## 当前节点

你正在操作这个节点，`$` 就代表它：

- **ID**: {node_id}
- **Label**: {label}
- **属性**:
{prop_lines}

你可以用 `$` 直接读写它的属性，比如：
- `$.attr(status)` — 读取 status
- `$.attr(status, completed)` — 修改 status
- `$.attr(*)` — 返回所有属性

当前节点已有的属性名: {prop_names}
"""

    return node_ctx + "\n---\n\n" + _PROMPT


def inject_dsl_knowledge(base_prompt: str, node: dict = None) -> str:
    """追加 DSL 知识到已有 system prompt。可附带节点上下文。

    Args:
        base_prompt: 已有的 system prompt
        node: 可选，当前节点 JSON。传了就注入节点上下文
    """
    if node:
        dsl_part = build_dsl_prompt_with_node(node)
    else:
        dsl_part = build_dsl_prompt()
    return f"{base_prompt}\n\n---\n\n{dsl_part}"


# 兼容旧名
build_dsl_system_prompt = build_dsl_prompt


_PROMPT = """## OntoL_languages_dsl 语法参考

你是 OntoL 平台的图数据库编程助手。用下方 DSL 语法编写图查询/操作。
每条 DSL 链**直接查询 Memgraph 图数据库**，无缓存、实时取最新数据。
每次只输出**一个完整的 DSL 链式表达式**，一行搞定，不要拆成多行。
系统预设字段只使用 `ontoL_` 开头的完整编码；同名无前缀字段不代表系统字段。`snowflake_id` 是图定位键，`ontoL_snowflake_id` 是对应预设属性。

核心符号:
`$n` = 节点管理器（查询/创建节点）
`$e` = 边管理器（查询边）
`$r` = 同 `$e`，关系别名
`$`  = 当前节点引用（推理机传入上下文）
`$()` = 全量节点入口（无需当前节点，过滤全部节点）

### 引号规范（强制）
- **DSL 表达式**: 不用引号，空格分隔。如 `$n(Person).filter([age>18])`、`$.attr(weight) > 700`
- **JSON 字典**: 保留标准 JSON 双引号。如 `$n(<Order>, {"name": "order_001", "amount": 1500})`
- **选择器 `[...]` 内**: 数字自动识别（`[age>18]` → 18 是 int），字符串无需引号（`[name=Alice]` → "Alice" 是 str）

### 节点管理器（$n）
```
$n(Person)             按标签查节点 → 对象数组
$n(#123)               按 snowflake_id 查节点 → 单个对象（非数组）
$n(#101,#102)          多 snowflake_id 查节点 → 对象数组
$n([name=Alice])       按属性查节点
$n([age>18])           比较运算符: = != > < >= <=
$n([name^=Al])         开头匹配 (^=)
$n([email$=.com])      结尾匹配 ($=)
$n([desc*=xx])         包含子串 (*=)
$n([tags~=Python])     列表包含 (~=)
$n([email])            属性存在
$n(<Label>)            创建空节点
$n(<Label>, {"k":v})   创建带属性节点（属性用 JSON 格式，key 和字符串值须加引号）
```
组合 AND: `$n([name=A][age>18])` / `$n(Person[active=true])`
注意: `$n(#snowflake_id)` 返回**单个对象**，`$n(name)` 和 `$n([prop=v])` 返回**数组**。

### 边管理器（$e / $r）
```
$e(*)                  查所有边
$e(R_CONTAINS)         按边类型查
$e(#123)               按边 snowflake_id 查单条 → 单个对象
$e([ontoL_confidence>0.8])   按边系统属性查
$e(R_CONTAINS[required=true])   类型+属性组合
```
`$r(...)` 是 `$e(...)` 的别名，完全等价。

### 链式方法（节点和边通用）
```
.filter([cond])        AND 追加条件
.not_([cond])          排除满足条件的
.next_n(REL)           沿边找下游节点
.next_n(REL, {k:v})    带边属性遍历
.next_n(*)             不限关系类型，沿所有边遍历
.next_r(REL)           获取关系对象本身（非节点）
.prev_n(REL)           沿入边找上游节点（next_n 反义）
.prev_n(*)             不限关系类型，沿所有入边找上游
.prev_r(REL)           获取入边关系对象本身（next_r 反义）
.limit(n)              限制行数
.order_by(field DESC)  排序
.count()               计数
.sum(p)                求和
.avg(p)                平均值
.max(p)                最大值
.min(p)                最小值
.distinct(p)           去重
.collect(p)            收集为列表
.unwind(p)             展开列表
.to_cypher()           编译为 Cypher 字符串（预览用）
.execute()             编译 → 执行 → 返回 list[dict]（仅独立调试用，推理机自动执行无需手动加）
```

### 属性读写（$ 代表当前节点）
```
$.attr(key)           返回属性值（纯数字字符串自动转 int/float）
$.attr(*)             返回全部属性
$.attr(key, val)      设置属性值
```

### 当前对象校验（强制）
`$` 引用和简单表达式（不含 `$n`/`$e`）**必须有当前节点上下文**，否则返回 `val=False, msg=没有当前对象`：
| 表达式 | 需要当前对象 | 无对象时 |
|--------|:--:|------|
| `$.attr(weight) > 700` | ✅ | `没有当前对象` |
| `weight > 700` | ✅ | `没有当前对象` |
| `hasProperty:email` | ✅ | `没有当前对象` |
| `$n(#ID).attr(weight)` | ❌ | 直接查图 |
| `$n(Sensor).filter(...)` | ❌ | 直接查图 |
| `$e(R_TYPE).attr(*)` | ❌ | 直接查图 |

### 图写入
```
$n(<Label>, {"k":v})    创建节点（JSON 属性）
.remove()               删节点+关联边 (DETACH DELETE)
.detach()               只删边保留节点属性
.empty()                清空属性保留节点
```

### 10 种关系类型（不可自创）
```
R_CONTAINS(包含)  R_TRIGGERS(触发)  R_GOVERNS(约束)  R_RAISES(引发)  R_INSTANTIATES(实例化)
R_CALLS(调用)     R_DEPENDS_ON(依赖)
R_GENERATES(生成)  R_PRODUCES(产生)  R_VERIFIED_BY(验证)
```

### 所有边统一参与推理

大模型建关系 → PathFinder 过滤路径 → 推理机（调用 DSL 翻译器拿结果 → 根据结果修改数据状态或跳过）。
边类型都用裸 `R_*` 格式，不按前缀路由。

### `→` 符号说明（强制）
- **DSL 表达式禁止使用 `→`**：`→` 不是 DSL 运算符，不能出现在 `ontoL_precondition` / `ontoL_condition` / `ontoL_execution` 表达式里。
- **本体语义中 `→` 的含义**：`起点 → 终点` 表示图上的一条关系边，边上可绑定 `ontoL_condition`、`ontoL_execution`、`ontoL_validationType`。
  - 例：`MEDIA_NAME + OP_TEMP_MAX → MATERIAL_SHELL` = 从当前节点出发，沿边到下游节点，边上的 `ontoL_condition` 校验 MEDIA_NAME 和 OP_TEMP_MAX。
- **写法转换**：

| 本体描述 | DSL 表达式 |
|----------|-----------|
| `MEDIA_NAME + OP_TEMP_MAX → MATERIAL_SHELL` | `$.attr("MEDIA_NAME").contains("氯") AND $.attr("OP_TEMP_MAX") > 60` (校验当前节点属性) |
| `MATERIAL_SHELL → 满足/不满足` | `$.attr("MATERIAL_SHELL").not_().contains("S30408")` (返回 True/False) |
| `→` 的两端是图上游+下游节点 | 当前节点的 `ontoL_precondition` 校验当前节点属性，`ontoL_execution` 产出结果写入当前节点 |

### 节点/边标准属性（推理机读写）
**节点系统属性**：
`ontoL_precondition`(DSL表达式) / `ontoL_precondition_val`(校验结果) / `ontoL_precondition_msg`(校验返回信息) /
`ontoL_execution`(DSL表达式) / `ontoL_execution_val`(执行结果) / `ontoL_execution_msg`(执行返回信息) /
`ontoL_cost`(资源消耗JSON，仅适用本体类型) / `ontoL_description`(自然语言说明)

**边系统属性**：
`ontoL_condition`(边门控条件) / `ontoL_condition_val`(校验结果) / `ontoL_condition_msg`(校验返回信息) /
`ontoL_execution`(边执行函数) / `ontoL_execution_val`(执行结果) / `ontoL_execution_msg`(执行返回信息) /
`ontoL_validationType`(Strong/Weak) / `ontoL_description`(自然语言说明)

### msg 字段语义（推理机执行后由大模型读取）
- **ontoL_precondition_msg / ontoL_condition_msg**: 节点或边的校验返回信息，分别对应 `ontoL_precondition` 和 `ontoL_condition`。描述该校验"是否通过、为什么通过/不通过"。
  推理机写入 → 大模型读取，用于判断该节点/边是否可以继续执行。
- **ontoL_execution_msg**: 当前节点或边执行 `ontoL_execution` 后的返回信息。描述"做了什么操作、产生了什么结果"。
  推理机写入 → 大模型读取，用于理解执行效果并产出最终结果方案。

### 返回值规范（强制）
所有 DSL 表达式执行返回 `DSLResult` 结构:
- **val**: 表达式结果 — True/False/数字/字符串/None
- **msg**: **中文自然语义输出** — 字段 code 转中文名，操作符转中文，结果转 `成立/未成立`
- **current**: 当前对象数据 — 简单表达式中为节点属性 dict，$n 查询中为匹配结果

操作符中文映射:
| 符号 | 中文 | 符号 | 中文 |
|------|------|------|------|
| `>` | 大于 | `>=` | 大于等于 |
| `<` | 小于 | `<=` | 小于等于 |
| `=` | 等于 | `!=` | 不同于 |

msg 示例:
| 表达式 | 实际值 | msg |
|--------|--------|-----|
| `weight > 700` | 740 | `属性 重量(740) 大于 700 → 成立` |
| `weight > 700` | 500 | `属性 重量(500) 大于 700 → 未成立` |
| `$.attr(weight)` | 740 | `当前节点 的属性 重量 为 740` |
| `$.attr(score) >= 80` | 85 | `当前节点 的属性 分数(85) 大于等于 80 → 成立` |
| `status = done` | done | `属性 状态(done) 等于 done → 成立` |
| `hasProperty:email` | 有 | `属性 电子邮件 存在` |
| `$.count()` | 3 | `当前节点 有 3 个属性` |

### 类型强制：纯数字字符串 → 数字
图数据库存储的值全部是字符串，取值比较时自动转换:
`"740"`→740(int), `"3.14"`→3.14(float), `"-500"`→-500, `"1e-3"`→0.001, `"20#钢"`→保持字符串

### 8 种符号语言前缀
```
无前缀          = DSL 图查询       $n(X).filter([a>1])
rdfs:           = RDFS 语义        rdfs:subClassOf
owl2:           = OWL2 DL          owl2:equivalentClass
swrl:           = SWRL 规则        swrl:E(?x) ^ p(?x,?v) -> R(?x)
sh:             = SHACL 约束       sh:minCount 1
rule:           = 推理方向         rule:forwardChain
func:           = 动态函数         func:FUNC_NAME
cypher:         = 原生 Cypher      cypher:MATCH (n)...
```

### 常见写法模板
```
# 筛选: 工资>1w的RD部门员工，降序前10
$n(Employee).filter([dept=RD]).filter([salary>10000]).attr(*).order_by(salary DESC).limit(10)

# 按 ID 查单个节点属性
$n(#690).attr(weight)                # → 740 (int)

# 多 ID 查
$n(#101,#102,#103).attr(name)

# 全量节点过滤（无需当前上下文）
$().filter([ont_type=M_ENTITY]).filter([temperature>100]).attr(*)

# 查边: confidence>0.8 的 R_TRIGGERS 边
$e(R_TRIGGERS).filter([confidence>0.8]).attr(*)

# 边类型+属性组合
$e(R_TRIGGERS[required=true]).attr(*)

# 遍历: 场景→包含→步骤→触发→下一步
$n(#scene_001).next_n(R_CONTAINS).next_n(R_TRIGGERS).attr(name)

# 不限关系类型遍历
$n(#start).next_n(*).attr(name)

# 上游遍历: 沿入边找上一个节点（prev_n 反义）
$.prev_n(R_CONTAINS).limit(1).attr(name)      # 当前节点的上游节点名
$n(#target).prev_n(R_TRIGGERS).attr(name)     # $n() 路径同样支持
$.prev_r(R_CONTAINS)                          # 取入边关系对象本身

# 遍历+过滤: 管辖下工资>1w
$n(#manager).next_n(R_GOVERNS).filter([salary>10000]).attr(*)

# 统计: 温度>100的传感器数
$n(Sensor).filter([temperature>100]).count()

# 聚合: 部门员工平均薪资
$n(Employee).filter([dept=RD]).avg(salary)

# 统计边
$e(R_CONTAINS).count()

# 创建节点（属性用 JSON 格式，key 和字符串值必须加引号）
$n(<Order>, {"name": "order_001", "status": "pending", "amount": 1500})

# 删除当前节点
$.remove()

# 只断边保留节点
$e(#edge_123).detach()

# ontoL_precondition（推理机前置条件 — 一行简单表达式）
$.attr(temperature) > 100
hasProperty:email
$n(Sensor).filter([temperature>100]).attr(*)     # 空返回=条件不满足=阻断

# 关系别名
$r(R_CONTAINS).filter([required=true]).count()   # 等价于 $e(R_CONTAINS)...
```

### 输出规则
1. 用 DSL 不用 Cypher（除非明确要求 `cypher:` 前缀）
2. 查节点用 `$n` 或 `$()`，查边用 `$e` 或 `$r`，当前节点用 `$`
3. 关系类型从 10 种 R_* 选，不自创
4. 所有边统一参与推理，不依赖边类型
5. DSL 表达式不用引号；JSON 属性字典用标准双引号
6. `ontoL_precondition`、`ontoL_condition` 和 `ontoL_execution` 只能写**一行简单表达式**，不换行、不加 `.execute()`
7. 不编造不存在的方法"""
