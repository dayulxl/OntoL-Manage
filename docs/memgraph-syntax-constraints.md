# Memgraph openCypher 语法约束规范

> **适用版本**：Memgraph 2.x+（Neo4j Bolt 协议兼容，openCypher 语法子集）。
> **核心原则**：Memgraph 的 openCypher 实现是 Neo4j Cypher 的**子集**，部分语法不兼容，不可照搬 Neo4j 文档。

---

## 一、ID 查询规范

### 1.1 禁止 `id()` 函数（项目强制，C6）

**全系统禁止在任何 Cypher 语句中使用 `id(n)` / `id(r)` / `id(e)` / `id(m)` 等原生 ID 函数**，一律使用 `snowflake_id` 属性查询。

| ✅ 正确 | ❌ 禁止 |
|---------|---------|
| `WHERE n.snowflake_id = $sf` | `WHERE id(n) = $nid` |
| `RETURN n.snowflake_id AS id` | `RETURN id(n) AS id` |
| `WHERE r.snowflake_id = $sf` | `WHERE id(r) = $rid` |

`snowflake_id` 是节点/边的普通属性，完整支持 `$param` 参数化：
```python
session.run("MATCH (n) WHERE n.snowflake_id = $sf RETURN n", sf=1234567890)
session.run("MATCH (n) WHERE n.snowflake_id IN $list RETURN n", list=[123, 456, 789])
```


---

## 二、字符串字面量规范

### 2.1 单引号 = 字符串，双引号 = 属性名

openCypher 中：
- **单引号 `'...'`** → 字符串字面量
- **双引号 `"..."`** → 属性 key 名称（与 SQL 的 `"column"` 类似）

**❌ 错误**：用双引号包裹字符串值。
```cypher
SET n.precondition = "$.attr(\"key\")"  -- 双引号被解析为属性名，语法错误
```

**✅ 正确**：用单引号包裹字符串值，内部双引号是普通字符。
```cypher
SET n.precondition = '$.attr("key").contains("val")'
```

### 2.2 Python 侧构造 Cypher 的引号策略

当属性值内容包含双引号（如 DSL 表达式 `$.attr("KEY") >= 60`）：

**策略 A**（推荐）：Python 用双引号字符串，Cypher 值用单引号包裹。
```python
dsl = '$.attr("MEDIA_NAME").contains("氯,盐水") AND $.attr("OP_TEMP_MAX") >= 60'
cypher = f"MATCH (n) WHERE n.snowflake_id = {sf} SET n.precondition = '{dsl}'"
# 产出: MATCH (n) WHERE n.snowflake_id = 995 SET n.precondition = '$.attr("MEDIA_NAME")...'
```

**策略 B**：Cypher 值用双引号包裹时，内部双引号需转义为 `\"`（不推荐，易出错）。
```python
# 不推荐，引号转义极易出错
cypher = f"SET n.precondition = \"{dsl.replace(chr(34), chr(92)+chr(34))}\""
```

### 2.3 值中含有单引号时

如果属性值本身含单引号，必须用双单引号转义（两个连续单引号 `''`）：
```python
val = "it's working"  # 含单引号
cypher_val = val.replace("'", "''")
cypher = f"SET n.description = '{cypher_val}'"
```

---

## 三、CREATE 属性映射限制

### 3.1 多属性 CREATE 的 Map 语法受限

**❌ 不推荐**：在 `CREATE` 中内联完整属性 Map（5+ 个属性时可能触发语法错误）。
```cypher
CREATE (n:M_RULE:Rule {
    name: 'xxx',
    code: 'xxx',
    ont_type: 'M_RULE',
    description: 'xxx',
    precondition: 'xxx',    -- 第 5+ 行可能触发 "extraneous input ','"
    ...
})
```

**✅ 推荐**：分两步 —— 先 CREATE 最小属性，再逐条 SET。
```cypher
CREATE (n:M_RULE:Rule {name: '氯离子应力腐蚀校验'}) RETURN n.snowflake_id as sf
-- 拿到 sf 后逐条 SET
MATCH (n) WHERE n.snowflake_id = 995 SET n.code = 'R_CL_SCC_VESSEL'
MATCH (n) WHERE n.snowflake_id = 995 SET n.ont_type = 'M_RULE'
MATCH (n) WHERE n.snowflake_id = 995 SET n.precondition = '$.attr("KEY") >= 60'
```

**说明**：Memgraph 对 `CREATE` 的属性 Map 解析存在行数/复杂度限制，简单 2-3 个属性通常可行，但长 Map 容易触发 `extraneous input ','` 错误。逐条 SET 是稳定方案。

### 3.2 边的 CREATE 也适用同样限制

边的属性 Map 同样不宜过长（建议 ≤ 4 个属性），超过则分步 SET。

---

## 四、已确认可用的 Neo4j 语法

以下 Neo4j Cypher 语法在 Memgraph 中正常工作：

| 语法 | 说明 |
|------|------|
| `CREATE (n:Label1:Label2 {prop: val})` | 多标签 + 少量属性 |
| `MATCH (n) WHERE n.snowflake_id = 123` | snowflake_id 属性查询，支持 `$param` |
| `MATCH (n)-[r]->(m) WHERE n.snowflake_id = 123` | 带关系的匹配 |
| `MATCH (n)-[*1..5]->(m)` | 变长路径 |
| `SET n.prop = val` | 单属性设置 |
| `SET n.prop1 = val1, n.prop2 = val2` | 逗号分隔多属性 SET（不跨行） |
| `CREATE (a)-[r:TYPE {p1: v1, p2: v2}]->(b)` | 边 + 少量属性 |
| `RETURN n.snowflake_id AS id` | 取 snowflake_id |
| `RETURN properties(n) as props` | 取全部属性 |
| `STARTS WITH`, `CONTAINS` | 字符串匹配 |
| `RETURN distinct ...` | 去重 |

---

## 五、自查清单（写 Cypher 前）

1. 所有 ID 查询是否用 `snowflake_id` 而非 `id(n)`/`id(r)`？→ **强制自查**：`grep -rn "id([ner])" . --include="*.py"` 结果必须为空
2. 字符串值含双引号？→ Cypher 用**单引号**包裹
3. 字符串值含单引号？→ 用两个连续单引号 `''` 转义
4. `CREATE` 的属性 Map 超过 4 行？→ 拆为 CREATE + SET
5. 所有 Cypher 字符串先做单引号转义再拼接

---

## 六、相关文档

- [graph-ops-sole-entry](graph-ops-sole-entry.md) — Memgraph 操作唯一出口规范
- [edge-relation-types.md](edge-relation-types.md) — 边关系类型体系
- [edge-reasoning-mode.md](edge-reasoning-mode.md) — 推理模式标注规范
