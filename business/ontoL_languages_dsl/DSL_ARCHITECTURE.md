# ontoL_languages_dsl 开发约束规范

> **父文档**: [ARCHITECTURE.md](../../ARCHITECTURE.md) — 项目级全局架构。本文件属于其 §1.2 目录中 `business/ontoL_languages_dsl/` 的模块级约束。

## 架构总览

```
ontoL_languages_dsl/
│
├── core/                         # 【核心引擎层】三段式管道: 拆词 → 路由 → 合并
│   ├── splitter.py               # 函数1: 逻辑拆分器 — AND/OR 拆解
│   ├── aggregator.py             # 函数3: 结果聚合器 — 布尔合并 + 语义拼接
│   ├── builder.py                # 链式方法实现 + $n/$e 选择器路由 + contains/has 终端标记
│   ├── compiler.py               # AST → Cypher 编译调度
│   └── context.py                # 不可变查询构建状态 (fork/append/别名)
│
├── utils/                        # 【工具层】无状态，无依赖
│   ├── compare.py                # 类型转换 (autoNumber) + 比较 (compare) + 终端检查 (containsCheck)
│   ├── parser.py                 # 选择器字符串解析 — parse_selector() / parse_conditions()
│   ├── semantic.py               # 中文语义消息生成
│   └── helpers.py                # 格式化 / 转义 / 别名生成
│
├── ast/                          # 【数据模型层】AST 中间表示
│   ├── nodes.py                  # AST 节点定义 (纯 dataclass 容器)
│   ├── visitor.py                # 访问者模式 → 生成 Cypher 片段
│   └── optimizer.py              # AST 优化
│
├── models/                       # 【数据模型层】图结构
│   ├── node.py                   # Node dataclass
│   ├── relationship.py           # Relationship dataclass
│   └── property.py               # PropertyRef: 属性引用 + 比较运算
│
├── engine/                       # 执行器
│   └── executor.py               # 编译 → 发 Memgraph → 返回结果
│
├── other_languages/              # 7 种符号语言 converter
│   ├── rdfs_converter.py
│   ├── owl2_converter.py
│   ├── swrl_converter.py
│   ├── shacl_converter.py
│   ├── rule_converter.py
│   └── func_converter.py
│
├── lang_classifier.py            # 对外入口 + 语言识别 + _DISPATCH 字典路由 (函数2)
├── execute.py                    # $n/$e/$. 链式 DSL 解析 + 图查询执行
├── simple_expr.py                # simple 类型 (兜底) — 没有前缀就是简单表达式: key>N / contains:key,val / hasProperty:key
├── syntax_validator.py           # 语法校验
├── exceptions.py                 # 异常类
├── dsl_prompt.py                 # LLM 提示词生成
├── __init__.py                   # 模块入口
├── README.md                     # 语言规范（面向用户）
├── DSL_ARCHITECTURE.md               # 本文件（面向开发者）
├── DSL_LOGIC.md                  # DSL 执行逻辑详细文档
└── cypher-mapping.md             # DSL ↔ Cypher 对照表
```

**数据流**：`表达式字符串` → `core/splitter` 拆 AND/OR → 逐原子 → `lang_classifier` classify + `_DISPATCH` 派发 → `execute.py` / `simple_expr.py` / `other_languages/` 执行 → `core/aggregator` 合并 → `(True/False, 中文语义)`

**系统字段编码契约**：DSL 属性引用精确匹配图属性编码。预设字段必须写完整的 `ontoL_` 前缀，例如 `$.attr("ontoL_precondition")`、`hasProperty:ontoL_condition`；无前缀同名属性只可能是普通属性，不能回退读取为系统字段。`snowflake_id` 等图定位键仍按图基础设施契约用于选择节点和边，不能据此省略预设属性的前缀。

---

## 三段式管道

```
lang_classifier.execute(expr, node_id, copy_props, copy_version)
  │
  ├─ core/splitter — 函数一: normalize → AND/OR 拆为子表达式列表
  │
  ├─ lang_classifier — 函数二: classify + _DISPATCH 字典路由 → 5 种 handler
  │     含 $ → dsl_chained    → execute.py
  │     前缀匹配 → 符号语言    → other_languages/ → converter → Cypher
  │     { 开头 → execution    → func_converter
  │     以上都没有 → simple    → simple_expr.py  (键值比较, 无需写前缀)
  │
  └─ core/aggregator — 函数三: AND 全真/OR 短路真 → 合并 True/False + 语义拼接
```

### 代码映射

| 函数 | 文件 |
|------|------|
| 函数一 (拆词) | `core/splitter.py` — `normalize()`, `splitAtoms()` |
| 函数二 (路由) | `lang_classifier.py` — `_executeAtom()` + `_DISPATCH` 字典 |
| 函数三 (合并) | `core/aggregator.py` — `asyncEvaluate()` |
| 入口 | `lang_classifier.py` — `execute()` |

---

## 依赖关系图

```
                        ┌──────────────────────────────┐
                        │          调用方               │
                        │  推理机 / Chat Agent / 校验   │
                        └─────────────┬────────────────┘
                                      │  expr + node_id + copy_props + copy_version
                                      ▼
                        ┌─────────────────────────────┐
                        │     lang_classifier.py      │
                        │     execute() 统一入口       │
                        │     _DISPATCH 字典路由       │
                        └──┬────────────┬────────────┬┘
                           │            │            │
              ┌────────────▼──┐  ┌──────▼──────┐  ┌──▼───────────────┐
              │ core/splitter │  │ execute.py  │  │ other_languages/ │
              │ core/aggregator│  │ $n/$e/$.    │  │ 7种符号语言       │
              │ 函数一 + 函数三│  │ DSL链式解析  │  │                  │
              └──┬────────────┘  └──┬──┬───────┘  └──────────────────┘
                 │                  │  │
                 │  ┌───────────────┘  │
                 │  │                  │
                 ▼  ▼                  ▼
         ┌──────────────────┐    ┌──────────┐
         │   simple_expr.py │    │ graph_ops│ ← 外部依赖
         │   键值比较(兜底)  │    │run_cypher│
         └──────────────────┘    │get_node  │
                                 └──────────┘

    ┌─────────────────────────────────────────────┐
    │ infra (execute.py 执行路径依赖)              │
    │                                             │
    │  core/          ast/          utils/        │
    │  builder.py     nodes.py      compare.py    │
    │  compiler.py    visitor.py    parser.py     │
    │  context.py     optimizer.py  semantic.py   │
    │  splitter.py                  helpers.py    │
    │  aggregator.py                             │
    └─────────────────────────────────────────────┘
```

---

## 0. 核心原则

### 0.1 单向依赖原则

依赖流必须单向向下，严禁下层依赖上层。

```
lang_classifier → core/aggregator, core/splitter, execute, simple_expr
execute → core/builder, core/compiler, core/context, utils/*, ast
core     → ast, models, utils/parser, utils/compare
ast      → models (ASTNode 持有 Node/Property 模型)
utils    → 无依赖 (纯函数)
```

**禁止**：`core` 直接依赖 `execute`；`models` 依赖 `core`。

### 0.2 不可变上下文原则

`Context` 对象一旦创建，严禁修改其自身属性。所有状态变更必须通过 `fork()` 创建新实例。

**禁止**：在 Builder 方法中直接修改 `self._ctx.attr = value`。

### 0.3 数据与逻辑分离

`models/` 仅包含数据结构（dataclass）和简单的序列化方法。

**禁止**：在 `models/` 中编写复杂的业务逻辑、AST 遍历或数据库交互代码。

### 0.4 AST 纯粹性

`ast/nodes.py` 中的节点类必须是纯数据容器。

**禁止**：在 ASTNode 子类中包含 `compile()` 或 `to_cypher()` 方法（编译逻辑必须归属于 Visitor）。

---

## 1. 模块级编码约束

### 1.1 models/ - 数据模型层

**约束**：只能使用 `@dataclass`，方法仅限 `__init__`, `to_cypher`(字面量), `__repr__`。**禁止**：引入 `core` 或 `engine` 的任何模块。

### 1.2 ast/ - 抽象语法树层

- **ast/nodes.py**：所有节点继承自 `ASTNode`，必须实现 `accept(self, visitor: Visitor)`。**禁止**：包含 Cypher 字符串拼接逻辑。
- **ast/visitor.py**：每个 `visit_xxx` 返回 `str` (Cypher 片段)。**禁止**：在 Visitor 中修改 AST 结构。
- **ast/optimizer.py**：输入输出必须是 ASTNode。**禁止**：直接生成 Cypher 字符串。

### 1.3 core/ - 核心逻辑层

- **core/context.py**：必须实现 `fork()` 方法。**禁止**：提供 `set_xxx` 等修改器方法。
- **core/builder.py**：唯一允许包含链式方法 (`filter`, `next_n`, `prev_n`) 的地方。每个链式方法必须：`fork()` → 实例化 ASTNode → `append_ast_node()` → 返回新 `Builder`。**禁止**：直接拼接 Cypher 字符串、直接调用 `engine.Executor`。
- **core/compiler.py**：只作为调度器 — 遍历 AST → Visitor/Optimizer → 拼接。**禁止**：包含 Cypher 语法细节。

### 1.4 utils/ - 工具层

无状态的工具函数。**禁止**：访问数据库或修改全局状态。

### 1.5 engine/ - 引擎层

- **engine/executor.py**：输入 Context/Cypher + Params，输出 `List[Dict]`。**禁止**：包含 DSL 语法逻辑。

---

## 2. 关键实现模式

### 2.1 链式调用标准模板

```python
def filter(self, selector_str: str) -> 'Builder':
    new_ctx = self._ctx.fork()
    conditions = SelectorParser().parse(selector_str)
    where_node = WhereNode(conditions=conditions)
    new_ctx = new_ctx.append_ast_node(where_node)
    return Builder(new_ctx)
```

### 2.2 DSL 正则优先规范

DSL 字符串解析优先用正则表达式，不逐字符扫描：
- `_split_chained_cmp()` — 正则 `_CMP_RE` + 递归消括号
- `_extract_balanced_parens()` — 唯一逐字符扫描（Python 不支持递归正则）
- `_parse_method_args()` — 正则按逗号分割，引号内不截断

---

## 3. 禁止清单

| # | 禁止事项 |
|---|----------|
| 1 | 在 `models/` 中 `import core` |
| 2 | 在 Builder 中直接返回 `self` |
| 3 | 在 ASTNode 中写 `if/else` 分支生成 Cypher |
| 4 | 在 Parser 中调用 Builder |
| 5 | 使用全局变量存储查询状态 |
| 6 | 在 `models/` 中编写业务逻辑/AST 遍历/数据库交互 |
| 7 | 在 ASTNode 子类中包含 `compile()` 或 `to_cypher()` |
| 8 | 在 Visitor 中修改 AST 结构 |
| 9 | 在 Optimizer 中直接生成 Cypher 字符串 |
| 10 | Builder 中直接拼接 Cypher 字符串 |
| 11 | Builder 中直接调用 `engine.Executor` |
| 12 | `core` 直接依赖 `engine` |

---

> **指令**：编写 OntoL_languages_dsl 代码时，严格参照上述约束。如果需求违反这些约束，请拒绝并解释架构原因。
