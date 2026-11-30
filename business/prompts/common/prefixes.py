"""8种编码前缀 + 边属性规范 — 全局共享。"""

ONTOLOGY_PREFIXES = """# 前缀约定（共 8 种编码前缀）

> 所有本体语义体系中的编码前缀，用于区分不同作用域的属性和关系类型。

| 序号 | 作用域 | 名称 | 编码前缀 | 格式示例 | 备注 |
|------|--------|------|----------|----------|------|
| 1 | 对象属性 / 程序属性 | OntoL_languages_dsl 图推理链式语言 | (无前缀，默认语言) | `$("Person").filter('[age>18]').val("name").execute()` | 系统默认函数语言，类 jQuery 链式语法，编译为 Cypher 执行 |
| 2 | 对象属性 | RDFS 语言 | `rdfs:` | `rdfs:subClassOf` | 也支持 RDFS 核心常量，不写前缀 |
| 3 | 对象属性 | OWL2 DL 语言 | `owl2:` | `owl2:equivalentClass` | OWL2 DL 语言为主 |
| 4 | 对象属性 | SWRL 语言 | `swrl:` | `swrl:Entity(?x) ^ hasProp(?x,?v) -> Result(?x)` | SWRL 语法 |
| 5 | 对象属性 | SHACL 语言 | `sh:` | `sh:minCount 1` | SHACL 语法 |
| 6 | 对象属性 | 规则设定 | `rule:` | `rule:forwardChain` / `rule:backwardChain` | 默认前链推理 |
| 7 | 对象属性 | 调用外部配置函数 | `func:` | `{"id":"图ID","execution":"函数名"}` | 不对接大模型，用 JSON 调用函数实现 |
| 8 | 图数据操作 | Cypher 查询语言 | `cypher:` | `cypher: MATCH (n:Person {name: 'Alice'}) RETURN n` | Memgraph 原生支持 openCypher 标准，用于图数据模式匹配、节点/关系的 CRUD 及图遍历 |

# 边属性规范（Memgraph Key-Value，仅标量类型）

所有关系（边）上的属性通过 Key-Value 形式存储。以下是标准边属性定义：

| 字段 | 类型 | 必填 | 说明 |
|------|------|:--:|------|
| `ontoL_validationType` | string | ✅ | 规则级别：`Strong`=强校验阻断 / `Weak`=弱校验提醒不阻断 |
| `ontoL_condition` | string | | 边的门控条件 DSL |
| `ontoL_execution` | string | | 边成立后执行的 DSL |
| `ontoL_description` | string | | 边的作用说明 |

**边属性示例**：

```
ontoL_validationType: "Strong"
ontoL_condition: "$.attr(\"OP_TEMP_MAX\") > 60"
ontoL_description: "温度超过 60 时进入规则校验"
```

> ⚠️ **核心约束**：Memgraph 边属性仅支持标量类型（String / Int / Float / Bool / DateTime / Duration / Point / List）。不支持 Map / JSON 嵌套。所有复合语义必须通过「扁平化 key-value」或「独立节点 + 关系」表达。
"""

ONTOLOGY_PREFIXES_SHORT = """# 8种编码前缀（符号语言，能用就用）

| 前缀 | 作用域 | 用途 | 示例 |
|------|--------|------|------|
| (无前缀) | 对象/程序属性 | OntoL_languages_dsl 默认语言 | `$("Person").filter('[age>18]').val("name").execute()` |
| `rdfs:` | 对象属性 | RDFS 语义 | `rdfs:subClassOf`, `rdfs:domain` |
| `owl2:` | 对象属性 | OWL2 DL | `owl2:equivalentClass` |
| `swrl:` | 对象属性 | SWRL 规则 | `swrl:Entity(?x) ^ hasProp(?x,?v) -> Result(?x)` |
| `sh:` | 对象属性 | SHACL 约束 | `sh:minCount 1`, `sh:pattern "^[0-9]+$"` |
| `rule:` | 对象属性 | 推理方向 | `rule:forwardChain`, `rule:backwardChain` |
| `func:` | 对象属性 | 动态函数 | {"snowflake_id":"雪花ID","execution":"函数名"} |
| `cypher:` | 图操作 | Cypher 查询 | `MATCH (n) WHERE n.name='X' RETURN n` |

# 边属性
标准边系统属性: ontoL_validationType, ontoL_condition, ontoL_execution, ontoL_description
节点同义词和查询变体分别使用 ontoL_synonym、ontoL_query_variant；它们属于 M_ROOT 节点预设，不是 R_ROOT 标准边字段。
"""
