"""Memgraph 操作规范 — 注入 LLM 上下文，告诉模型各种图操作的正确 Cypher 写法。

使用方式:
    from business.prompts.common.db import MEMGRAPH_OPS_SPEC
    prompt = f"... {MEMGRAPH_OPS_SPEC} ..."
"""

MEMGRAPH_OPS_SPEC = r"""
## Memgraph 图数据库操作规范

你操作的是 Memgraph 图数据库（openCypher 语法，Neo4j Cypher 的**子集**）。
以下规则必须严格遵守，违反任何一条都会导致语法错误或数据错误。

---

### 一、Label 映射（ont_type → Memgraph Label）

Memgraph 中节点的 Label 是**裸英文单词**，不是 `M_` 前缀的 ont_type 字符串。
创建节点时必须同时设置 `ont_type` 属性和 Memgraph Label：

| ont_type | Memgraph Label |
|----------|---------------|
| M_ENTITY | Entity |
| M_BEHAVIOR | Behavior |
| M_RULE | Rule |
| M_SCENE | Scene |
| M_ACTOR | Actor |
| M_EXCEPTION | Exception |
| M_QUALITY | Quality |
| M_EVENT | Event |
| M_TEMPLATE | Template |

**正确示例**：
```cypher
MERGE (n {name: '工艺专业'})
SET n.ont_type = 'M_ENTITY'
SET n:Entity
```

---

### 二、创建节点

#### 2.1 新节点（MERGE 幂等）

按 `name` 匹配，不存在则创建。**必须同时写 Label 和 ont_type**。

```cypher
MERGE (n {name: '节点名称'})
SET n += {code: 'CODE', create_time: 1784784272, update_time: 1784784272}
SET n.ont_type = 'M_ENTITY'
SET n:Entity
```

**强制属性**：`name` / `code` / `ont_type` / `create_time` / `update_time`
**系统预设属性**：`ontoL_ont_type` / `ontoL_description` / `ontoL_verification_state` 等，以实际模板字段为准；业务自定义字段使用自身编码。图定位用的无前缀键须与对应预设属性同步。

#### 2.2 批量创建（UNWIND）

```cypher
UNWIND $batch AS row
MERGE (n {name: row.name})
SET n += row.props
SET n.ont_type = row.ont_type
SET n:Entity
```

---

### 三、查询节点

#### 3.1 按名称查

```cypher
MATCH (n {name: '工艺专业'}) WHERE n.copy_version IS NULL RETURN n
```

#### 3.2 按 snowflake_id 查

```cypher
MATCH (n) WHERE n.snowflake_id = 869266704004419584 RETURN n
```

#### 3.3 按 code 查

```cypher
MATCH (n:Entity {code: 'VESSEL'}) WHERE n.copy_version IS NULL RETURN n
```

#### 3.4 模糊搜索

```cypher
MATCH (n) WHERE n.name CONTAINS '工艺' AND n.copy_version IS NULL RETURN n
```

#### 3.5 区分原始数据 vs 副本数据

```cypher
-- 只查原始数据（无 copy_version）
MATCH (n) WHERE n.copy_version IS NULL ...

-- 只查某副本空间
MATCH (n) WHERE n.copy_version = 'abc123' ...

-- 查某副本中对应某原始节点的副本
MATCH (n) WHERE n.copy_version = 'abc123' AND n.source_id = 1021 RETURN n
```

---

### 四、创建边

#### 4.1 新边（按两端节点 snowflake_id，一个字面量一个参数化不行）

⚠️ **关键限制**：Memgraph **不支持** `MATCH (a), (b) WHERE ... CREATE (a)-[e]->(b)` 双 MATCH 语法。
也**不支持** `MATCH (a) MATCH (b)` 连续 MATCH。

**唯一正确写法**：用 `WITH` 分隔两个 MATCH。

```cypher
-- ✅ 唯一正确写法
MATCH (a) WHERE a.snowflake_id = 869266704004419584
WITH a
MATCH (b) WHERE b.snowflake_id = 869266704008613888 AND b.copy_version IS NULL
CREATE (a)-[e:R_CONTAINS]->(b)
SET e.ontoL_validationType = 'Weak'
SET e.ontoL_description = '工艺专业包含容器数据表'
SET e.create_time = 1784784272
SET e.update_time = 1784784272
```

⚠️ **edge_type 是原生 Cypher 关系类型**，写在方括号里用冒号前缀（如 `[e:R_CONTAINS]`），
**不是** `e.type` 属性。`type(e)` 是只读的内置函数。

#### 4.2 边类型命名规范

10 种标准关系，统一使用裸 `R_*` 格式：

`R_CONTAINS` / `R_TRIGGERS` / `R_GOVERNS` / `R_RAISES` / `R_INSTANTIATES` / `R_CALLS` / `R_DEPENDS_ON` / `R_GENERATES` / `R_PRODUCES` / `R_VERIFIED_BY`

推理机不区分边类型，所有边统一参与推理。

#### 4.3 创建边的注意事项（⚠️ 重要）

**① 目标节点必须过滤 copy_version**：

```cypher
-- ✅ 正确：限制只连原始节点
MATCH (a) WHERE a.snowflake_id = 869266704004419584
WITH a
MATCH (b) WHERE b.snowflake_id = 869266704008613888 AND b.copy_version IS NULL
CREATE (a)-[e:R_CONTAINS]->(b)
...

-- ❌ 错误：没过滤 copy_version，如果存在同名副本节点也会被匹配
MATCH (a) WHERE a.snowflake_id = 869266704004419584
WITH a
MATCH (b) WHERE b.snowflake_id = 869266704008613888
CREATE ...
```

**② `merge_edge_by_name` 的局限**：

`merge_edge_by_name` 按 `{name: 'xxx'}` 匹配两端节点，**不自动过滤 copy_version**。
如果图中存在 name 相同、copy_version 不为空的副本节点，会**同时匹配到原始节点和副本节点**，造成多余的边。

```python
# ⚠️ 会匹配所有 name='容器数据表' 的节点（原始+副本都匹配）
await merge_edge_by_name('工艺专业', '容器数据表', 'R_CONTAINS', props)
# 结果：如果原始 #939 和副本 #996 都叫"容器数据表"，两条边都会创建

# ✅ 精确控制用原生 Cypher + copy_version 过滤
```

**结论**：批量精确操作（指定节点 snowflake_id / 改边类型 / 绕过副本）**必须手写 Cypher**，不能用 `merge_edge_by_name`。

---

### 五、更新属性

#### 5.1 更新节点属性（逐条 SET）

⚠️ Memgraph **不支持** `SET n += $props` 用于更新（仅 MERGE 时可接受简单 map）。
**必须逐条 SET**，多个 SET 用空格分隔不用逗号：

```cypher
-- ✅ 正确：逐条 SET
MATCH (n) WHERE n.snowflake_id = 869266704004419584
SET n.ontoL_description = '新描述'
SET n.update_time = 1784784272

-- ❌ 错误：逗号分隔多 SET
MATCH (n) WHERE n.snowflake_id = 869266704004419584 SET n.a = 1, n.b = 2
```

#### 5.2 更新边属性

```cypher
MATCH (a)-[e:R_CONTAINS]->(b) WHERE a.snowflake_id = 869266704004419584 AND b.snowflake_id = 869266704008613888
SET e.ontoL_description = '新描述'
SET e.update_time = 1784784272
```

---

### 六、删除

#### 6.1 删除节点（DETACH DELETE 清理关联边）

```cypher
MATCH (n) WHERE n.snowflake_id = 869266704277049344 DETACH DELETE n
```

#### 6.2 只删边不删节点

```cypher
MATCH (a)-[e:R_CONTAINS]->(b) WHERE a.snowflake_id = 869266704004419584 AND b.snowflake_id = 869266704277049344 DELETE e
```

#### 6.3 按名称批量删边

```cypher
MATCH (a)-[e]->(b) WHERE a.name = '工艺专业' AND b.name = '容器数据表' AND b.copy_version IS NULL DELETE e
```

---

### 七、修改边的类型

⚠️ **核心事实**：Memgraph 的 `type(e)` 是**只读内置函数**，边的类型在创建时确定，**创建后不可修改**。
**不存在** `SET type(e) = '...'` 或修改边类型属性的语法。

要改变一条边的类型（如 `R_CONTAINS` → `R_TRIGGERS`），**唯一正确做法是先删旧边再建新边**。

#### 7.1 正确操作顺序（三步）

```
Step 1: 读取旧边的全部属性
Step 2: 删除旧边
Step 3: 创建新边（新类型 + 旧属性 + update_time 更新）
```

**完整示例**（R_CONTAINS → R_TRIGGERS）：

```python
# Step 1: 读旧边属性
r = await sess.run(
    f"MATCH (a)-[e]->(b) WHERE a.snowflake_id = {aid} AND b.snowflake_id = {bid} "
    f"AND type(e) = 'R_CONTAINS' "
    f"RETURN properties(e) AS props"
)
rec = await r.single()
old_props = dict(rec['props'])

# Step 2: 删旧边
await sess.run(
    f"MATCH (a)-[e:R_CONTAINS]->(b) "
    f"WHERE a.snowflake_id = {aid} AND b.snowflake_id = {bid} DELETE e"
)

# Step 3: 建新边（保留旧属性，更新 update_time）
await sess.run(
    f"MATCH (a) WHERE a.snowflake_id = {aid} "
    f"WITH a "
    f"MATCH (b) WHERE b.snowflake_id = {bid} AND b.copy_version IS NULL "
    f"CREATE (a)-[e:R_TRIGGERS]->(b) "
    f"SET e.ontoL_validationType = $vt "
    f"SET e.ontoL_description = $desc "
    f"SET e.create_time = $ct "
    f"SET e.update_time = $ut",
    vt=old_props.get('ontoL_validationType', 'Weak'),
    desc=old_props.get('ontoL_description', ''),
    ct=old_props.get('create_time', now_ts),
    ut=now_ts,
)
```

#### 7.2 改边类型时绝对不能做的事

| ❌ 禁止操作 | 原因 | 后果 |
|------------|------|------|
| `SET type(e) = 'R_...'` | `type()` 只读，不是可写属性 | 语法错误 |
| 用 `merge_edge_by_name` 改边 | 按 name 匹配不区分 copy_version，会误连副本节点 | 多出错误边 |
| `MATCH (a), (b) WHERE ... CREATE` | Memgraph 不支持逗号分隔的 MATCH | 语法错误 |
| `MATCH (a) MATCH (b)` 连续 MATCH | Memgraph 不支持 | 语法错误 |
| `CREATE ... SET e = $props` | 属性 Map 赋值不稳定，长 map 直接报错 | 语法错误 |
| `SET e.a = 1, e.b = 2` | 逗号分隔多 SET 不支持 | 语法错误 |
| 不先读旧属性就删 | 旧边有 ontoL_description / create_time 等宝贵数据 | 数据丢失 |
| 忘了 `b.copy_version IS NULL` | 会连到副本节点上 | 错误边 |

#### 7.3 Key 提醒

> **边的操作只有三种**：CREATE（建）、SET 属性（改属性值）、DELETE（删）。
> **改边类型 = DELETE + CREATE**。没有第四种操作。没有捷径。
> **边属性修改只能逐条 SET**，不能用 `SET e += $props`，不能用逗号。

---

### 八、字符串与引号规范

- **单引号 `'...'`** = 字符串字面量
- **双引号 `"..."`** = 属性 key 名称
- 字符串值**必须用单引号包裹**
- 值内含单引号 → 用两个连续单引号 `''` 转义

```cypher
-- ✅ 正确
SET n.ontoL_precondition = '$.attr("MEDIA_NAME").contains("氯,盐水") AND $.attr("OP_TEMP_MAX") >= 60'

-- ✅ 值含单引号转义
SET n.ontoL_description = 'it''s working'

-- ❌ 错误：双引号包裹字符串
SET n.ontoL_precondition = "$.attr(\"MEDIA_NAME\")"
```

---

### 九、常见陷阱速查

| 陷阱 | ❌ 错误 | ✅ 正确 |
|------|---------|---------|
| snowflake_id 查 | `WHERE n.snowflake_id = $sf` | `n.snowflake_id = 869266704004419584` |
| 双 MATCH | `MATCH (a) MATCH (b) CREATE ...` | `MATCH (a) ... WITH a MATCH (b) ... CREATE ...` |
| CREATE 多属性 | `CREATE (n {a:1, b:2, c:3, d:4, e:5})` | CREATE + 逐条 SET |
| SET 逗号 | `SET n.a = 1, n.b = 2` | `SET n.a = 1 SET n.b = 2` |
| 字符串引号 | `"字符串"` | `'字符串'` |
| 忘写 copy_version 过滤 | `MATCH (n) WHERE n.name = 'x'` | `... AND n.copy_version IS NULL` |
| 副本节点连边 | 连到 copy_version 节点 | CREATE 时 `AND b.copy_version IS NULL` |
| Label 写成 ont_type | `SET n:M_ENTITY` | `SET n:Entity` |
| edge type 写成属性 | `SET e.type = 'R_CONTAINS'` | 方括号里写: `[e:R_CONTAINS]` |
| **改边类型** | `SET type(e) = 'R_xxx'` | **删旧边 → 读属性 → 建新边（三步）** |
| merge_edge_by_name 误连副本 | 不传 copy_version 过滤 | 精确操作用原生 Cypher |
| 边属性批量 SET | `SET e += $props` | 逐条 `SET e.p1 = v1 SET e.p2 = v2` |

---

### 十、get_node / search_nodes 参数规范

后端 `graph_ops.py` 暴露的查询函数：

| 函数 | 用途 | 关键参数 |
|------|------|----------|
| `get_node(snowflake_id)` | 按 snowflake_id 查节点 | `snowflake_id: int` |
| `search_nodes(keyword, copy_version)` | 按名称模糊搜索 | `keyword: str`，`copy_version=None` 搜原始 |
| `get_relationships(node_sf)` | 查节点所有出入边 | `node_sf: int` |
| `run_cypher(query, params)` | 执行任意 Cypher | `query: str`, `params: dict` |
| `merge_node(name, props, ont_type, labels)` | MERGE 幂等写入节点 | 见第二节 |
| `merge_edge_by_name(subj_name, obj_name, edge_type, props)` | 按名称匹配两端建边 | ⚠️ 不区分 copy_version，会误连副本 |

---

### 十一、查重 / 去重

```cypher
-- 查某个 name 在原始空间是否存在
MATCH (n {name: '工艺专业'}) WHERE n.copy_version IS NULL RETURN count(n) AS cnt

-- 查某个 name 的副本节点
MATCH (n {name: '工艺专业'}) WHERE n.copy_version = 'abc123' RETURN n
```
"""

# 简短版 — 仅语法约束，用于 token 受限场景
MEMGRAPH_OPS_BRIEF = r"""
## Memgraph 语法约束（简表）

1. **Label 映射**: M_ENTITY→Entity, M_BEHAVIOR→Behavior, M_RULE→Rule, M_SCENE→Scene, M_ACTOR→Actor, M_EXCEPTION→Exception, M_QUALITY→Quality
2. **snowflake_id 支持 $param**: `WHERE n.snowflake_id = $sf`，Memgraph n.snowflake_id 属性支持参数化
3. **双 MATCH 用 WITH**: `MATCH (a) WHERE ... WITH a MATCH (b) WHERE ... CREATE (a)-[e:TYPE]->(b)`
4. **CREATE 多属性拆 SET**: CREATE 只放 1-2 个属性，其余逐条 `SET n.prop = val`（不用逗号）
5. **字符串用单引号**: `SET n.p = '值'`，不用双引号
6. **过滤 copy_version**: 查原始数据加 `WHERE n.copy_version IS NULL`
7. **edge type 方括号里写**: `[e:R_CONTAINS]`，不是 `SET e.type = '...'`
"""
