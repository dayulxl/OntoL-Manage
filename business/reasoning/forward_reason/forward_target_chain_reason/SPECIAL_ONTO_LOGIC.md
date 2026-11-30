# 推理机整体推理逻辑

> 最后更新: 2026-08-01

---

## 一、概述

### 1.1 推理机是什么

推理机是一套**图推理引擎**，输入起始节点 + 寻路参数，在副本空间（沙盒）中执行全部推理操作，输出 `edge_card`（推理边卡片）。全程不触碰原始图数据。

### 1.2 为什么需要推理机

图数据库中存储了大量本体节点（M_ENTITY / M_BEHAVIOR / M_RULE / M_SCENE / M_ACTOR / M_QUALITY / M_EXCEPTION）和关系边（R_TRIGGERS / R_CONTAINS / R_GOVERNS / 等 12 种）。这些节点和边构成了复杂的有向图网络。推理机的职责是：

1. **沿路径传播状态**：从起点出发，按边方向逐跳推理
2. **校验合法性**：每个节点的 precondition（前置条件）是否满足
3. **执行动作**：每个节点的 execution（执行动作）产生什么结果
4. **阻断传导**：不合法节点如何影响下游
5. **输出卡片**：将推理结果结构化输出，供大模型和前端消费

### 1.3 核心原则

| 原则 | 说明 |
|------|------|
| **副本隔离** | 一切推理在副本空间，禁止触碰原始节点 |
| **图数据库即状态** | 不维护内存映射 / 缓存，所有状态落盘在图 DB |
| **节点只管自己** | 不预判下游状态，下游由自己的 precondition 独立判断 |
| **单向传导** | 不做反向追溯，不追加上游信息 |
| **宽容执行** | 属性缺失不抛异常（跳过校验）；precondition DSL 报错/不通过 → 级联阻断 |
| **内存优先，统一刷 DB** | impact 字段先写内存，节点处理完后统一 `_flushImpactFields` |

---

## 二、四步流水线总览

```
用户/大模型指定起始节点
        │
        ▼
┌──────────────────────────────────────────────────────┐
│  Step 0 — 寻路（PathFinder）                          │
│  在原图中找到从起始节点出发的路径                        │
│  产出: {nodes: [...], edges: [...]}                  │
│  文件: step0_find_path.py                            │
└──────────────────────────────────────────────────────┘
        │ nodes + edges
        ▼
┌──────────────────────────────────────────────────────┐
│  Step 1 — 公理校验（chain_step0_check）                │
│  校验所有路径节点的继承冲突 + 种子节点 precondition       │
│  冲突 → 全停，不进入后续步骤                           │
│  文件: step1_check.py                                │
└──────────────────────────────────────────────────────┘
        │ ✅ 通过
        ▼
┌──────────────────────────────────────────────────────┐
│  Step 2 — 复制克隆（chain_clone_and_relink）           │
│  以边为中心：收集端点 → 克隆节点 → 逐边克隆              │
│  全部在副本空间（copy_version）执行                     │
│  文件: step2_clone.py                                │
└──────────────────────────────────────────────────────┘
        │ 副本空间的节点 + 边
        ▼
┌──────────────────────────────────────────────────────┐
│  Step 3 — 推理返回（chain_step2_reason）               │
│  沿路径边序贯推理：每条边触发六步校验链                   │
│  产出 edge_card + 状态写入副本节点/边                   │
│  文件: step3_reason.py                               │
└──────────────────────────────────────────────────────┘
```

### 2.1 两个二级入口

| 入口 | 函数 | 适用场景 | 走哪些步 |
|------|------|---------|:--:|
| 沙盘推演 | `walk_edge_chain_by_mode` | 首次推理 / 完整推演 | 0 → 1 → 2 → 3 |
| Chat Agent | `filter_engine` | 大模型调用，传入已过滤的节点边 | 1 → 2 → 3 |
| 再次推理 | `re_infer_cope` | 修改副本属性后快速重推理 | 仅 3 |

### 2.2 初始节点赋值参数（init_node_props）

所有推理入口（`filter_engine` / `walk_edge_chain_by_mode` / `reclone_by_cope_mode` / `ChainReasoningEngine.walk_edge_chain` / `forward_target_chain_reason`）支持 `init_node_props`（dict，属性名→属性值）：在 Step 2 克隆种子节点后，动态覆盖到种子副本节点再推理。`update_node_props` 内部过滤 None，**无值的属性不覆盖**（保持副本节点原属性）。工具层 `call_reasoner` 用 JSON 字符串 `init_node_props_json`。

### 2.3 副本多实例复制（multi_instance）

节点 `db_dynamic_source` 可内嵌 `multi_instance` 配置，查询返回多行时支持副本多实例复制：

```json
{
  "db_source": {"db_code": "example_datasource", "db_name": "example_db"},
  "multi_instance": {"multi": "true", "follow": "true"}
}
```

上例省略 `query` 和 `props`，须在节点 `db_sim` 属性另设 `{"table":"entity","id":123}`，按条件取整行并直接写入同名动态属性。复杂查询则在 `db_source` 中设置 `"query":"SELECT * FROM entity WHERE id = :id"`，同时移除节点 `db_sim`；需要重命名结果列时再设置 `"props":{"name":"name"}`。

`db_source.query` 与节点属性 `db_sim` 二选一。复杂查询配置 `query`（可使用 `:字段名` 绑定节点属性）；取表中整行数据时省略 `query`，将 `db_sim` 设置为 JSON，例如 `{"table":"entity","id":123}`，其中 `table` 是表名，其余键值是等值查询条件。`db_sim` 简写适用于 SQLite、MySQL、Oracle 数据源。

配置 `props` 时，只把指定的结果列映射到节点属性，且不能映射到推理机内部字段；完全省略 `props` 时，把结果列直接写入同名动态属性（保留副本标识、推理配置等内部属性）。显式配置空对象 `"props": {}` 表示不写入结果列。查询结果仍保存在 `ontoL_db_dynamic_source_val`。`db_sim` 的表名和列名支持中文及 SQL 保留字，查询条件按参数绑定。

| 字段 | true | false（默认） |
|------|------|--------------|
| `multi` | 查询返回 N 行 → 克隆 N 个副本实例（一行一个，各自独立 snowflake_id，source_id 同指向原始节点） | 取第一行 → 克隆 1 个副本（跟原来一样） |
| `follow` | 下游节点同比例复制（复制上游实例数），并继续向下游级联 | 下游跟原来一样（1 个实例） |

边复制：上游 N 实例 → 下游 N 实例，**一一对应 N 条边**（src[i] → tgt[i]）。

实现：Step 2 克隆阶段（`chain_clone_and_relink`）解析 multi/follow → multi 节点预查询并按行数克隆，每行映射对应数据 → follow 级联下游按份数复制。种子节点带运行时属性，或预查询报错时，Step 2 先保留单副本，Step 3 再用副本当前属性查询并按宽容规则处理错误。

---

## 三、Step 0 — 寻路 详细

### 3.1 数据结构

**PathFinder 返回的统一格式**：

```python
{
    "nodes": [
        {"snowflake_id": 869266704004419584, "labels": ["M_ENTITY"]},
        {"snowflake_id": 869266704004419585, "labels": ["M_SCENE"]},
        ...
    ],
    "edges": [
        {"snowflake_id": 869266704004419601, "type": "R_CONTAINS",
         "source_snowflake_id": 869266704004419584,
         "target_snowflake_id": 869266704004419585},
        ...
    ],
    # 以下字段按寻路模式附加:
    "path_length": 3,       # shortestPath / weightedPath
    "total_weight": 12.5,   # weightedPath
    "total_score": 8.0,     # minCostPath / maxValuePath
    "max_depth": 5,         # fullChainPath
}
```

**关键约定**：
- 节点只保留 `snowflake_id` 和 `labels`（不含 props），轻量传输
- 边只保留 `snowflake_id`、`type`、`source_snowflake_id`、`target_snowflake_id`
- Step 2 克隆时会根据 `snowflake_id` 重新从图 DB 拉取完整属性

### 3.2 五种寻路模式

#### 模式 00 — 最短路径 `shortestPath(start, end)`

```
算法: Memgraph BFS（[*bfs] 语法）
Cypher: MATCH path = (a {snowflake_id: $start})-[*bfs]->(b {snowflake_id: $end})
        RETURN nodes(path), relationships(path), size(relationships(path)) AS hops
        LIMIT 1
过滤: 路径中所有节点和边的 copy_version 必须为空
返回: 单条最短路径 + path_length
```

- BFS 保证路径边数最少
- 同长度多条路径 → 返回第一条（Memgraph 内部顺序）
- 无路径 → 返回空 `{nodes: [], edges: []}`，推理终止

#### 模式 01 — 权重最优路径 `weightedPath(start, end, weightMode)`

```
算法: 枚举所有路径 → 按 ontoL_weight_value 求和 → 排序选最优
Cypher: MATCH (a {snowflake_id: $start}), (b {snowflake_id: $end})
        MATCH p = (a)-[*..10]-(b)
        RETURN nodes(p), relationships(p), size(relationships(p)) AS hops
        LIMIT 200
过滤: 路径中所有节点和边的 copy_version 必须为空
排序:
  weightMode="highest" → 取 total_weight 最大
  weightMode="lowest"  → 取 total_weight 最小
total_weight = sum(e.ontoL_weight_value for e in path_edges)
```

- 搜索深度上限 `_MAX_SEARCH_DEPTH = 10`
- 候选路径上限 `_MAX_CANDIDATE_PATHS = 200`
- `ontoL_weight_value` 是边的系统属性（定义在 `ontol_domain_attr` 表，关联 `DM_R_ROOT`）

#### 模式 02 — 全链路展开 `fullChainPath(start, edgeType)`

```
算法: BFS 层级展开
  首跳: 起始节点 → 限定边类型(edgeType) → 第一层目标
  后续: 不限边类型，BFS 展开所有出边
  终止: 深度 > 20 或 节点数 >= 500

Cypher（每层）:
  MATCH (n {snowflake_id: $sf})-[e]->(m)
  WHERE (m.copy_version IS NULL OR m.copy_version = '')
    AND (e.copy_version IS NULL OR e.copy_version = '')
  RETURN e, m.snowflake_id AS tsf
```

- 首跳限定边类型（如只从 `R_TRIGGERS` 出发），后续不限
- 不执行推理，仅收集节点和边
- 队列结构对齐 Step 3 的 BFS（`queue → level → enqueued → queue`）
- 上限：500 节点 + 20 层

#### 模式 03 / 04 — 自定义打分 `minCostPath` / `maxValuePath`

```
minCostPath(start, end, costFn):
  枚举所有路径 → 按 costFn(e) 求和 → 选最小
  默认 costFn: lambda e: float(e.get("ontoL_weight_value", 0))

maxValuePath(start, end, valueFn):
  枚举所有路径 → 按 valueFn(e) 求和 → 选最大
  默认 valueFn: lambda e: float(e.get("ontoL_weight_value", 0))
```

- 和 weightedPath 共用 `_scoredPath` 实现
- 自定义 `scoreFn` 是 `Callable[[dict], float]`，从边属性 dict 提取分值
- 支持 `"03:my_cost_prop"` 指定自定义属性名（`filterPath` 的 `pickMode` 参数）

### 3.3 filterPath — 路径过滤 + 优选

`filterPath` 在寻路结果上做**二次过滤和优选**，不重新走图数据库。

**固定条件过滤**：

| 参数 | 过滤逻辑 |
|------|---------|
| `nodeName` | 节点 `name` 属性包含此子串 |
| `nodeProps` | 节点属性 dict 精确匹配（全部 key 都等值） |
| `edgeType` | 边 `type` 等于此值 |
| `edgeProps` | 边属性 dict 精确匹配 |

**Lambda 条件过滤**（`node_conditions_json` / `edge_conditions_json`）：

| op | 逻辑 | 示例 |
|----|------|------|
| `eq` | `str(props["field"]) == str(value)` | `{"field":"ont_type","op":"eq","value":"M_ENTITY"}` |
| `ne` | 不等于 | |
| `gt` / `gte` | `float(props["field"]) > value` | `{"field":"capacity","op":"gt","value":"100"}` |
| `lt` / `lte` | 小于 / 小于等于 | |
| `contains` | `str(value) in str(props["field"])` | |
| `in` | `str(props["field"]) in [v1,v2,...]` | value 逗号分隔 |
| `exists` | `props.get("field") is not None` | |
| `not_exists` | 不存在 | |

多条件 AND 连接。

**路径优选**（`pickMode`）：

| pickMode | 语义 | 逻辑 |
|:--------:|------|------|
| `"03"` | 最小代价 | 过滤后多条边 → `min(edges, key=lambda e: e["ontoL_weight_value"])` |
| `"03:my_prop"` | 最小代价(自定义) | `min(edges, key=lambda e: e["my_prop"])` |
| `"04"` | 最大价值 | `max(edges, key=lambda e: e["ontoL_weight_value"])` |
| `"04:my_prop"` | 最大价值(自定义) | `max(edges, key=lambda e: e["my_prop"])` |

### 3.4 数据隔离

所有寻路查询**强制过滤 `copy_version`**：

```
节点: n.copy_version IS NULL OR n.copy_version = ''
边:   e.copy_version IS NULL OR e.copy_version = ''
```

确保 PathFinder 永远只返回原始图数据，不会被旧副本节点/边污染。这是全链路推理隔离的第一道防线。

---

## 四、Step 1 — 公理校验 详细

### 4.1 职责

校验所有路径节点的**继承合法性**。输入来自 Step 0 的 `path_edges`（边列表），从中提取所有端点 → 逐个检查。

### 4.2 校验流程

```
输入 path_edges（Step 0 产出）
  │
  ├─ ① 收集端点
  │     遍历每条边 → get_edge_by_snowflake_id(edge_sf)
  │       → 收集 source_sf + target_sf
  │     + seed_snowflake_id（如果有）
  │     → 去重得到唯一端点集合
  │
  ├─ ② 逐个校验
  │     for each nsf in endpoints:
  │       ├─ get_node(nsf) → 拿原始节点
  │       │    └─ 不存在 → 阻断，返回 error 事件
  │       │
  │       └─ 查节点 props 中是否有 relationship 字段
  │            ├─ 有 → climb_relationship_chain(nsf, rel_type)
  │            │        → 沿 R_SUBCLASS_OF 爬祖先链
  │            │        → merge_inherited_props(ancestors, node)
  │            │        → 检查是否有属性互斥冲突
  │            │        → 有冲突 → 阻断，返回 error 事件
  │            │
  │            └─ 没有 → 跳过，该节点不需继承校验
  │
  └─ 全部通过 → 返回 None（无阻断事件）
```

### 4.3 阻断规则

| 场景 | 后果 |
|------|------|
| 原始节点不存在 | `⛔ Step 1 校验阻断 — 原始节点 sf=XXX 不存在` → 推理全停 |
| 继承链父节点属性互斥冲突 | `⛔ Step 1 校验阻断 — 节点「XX」继承链父节点属性互斥冲突` → 推理全停 |
| 全部通过 | 返回 None → 进入 Step 2 |

**注意**：Step 1 只检查公理合法性（继承冲突），不检查 precondition。precondition 校验在 Step 3 推理时执行。

### 4.4 函数签名

```python
chain_step0_check(seed_sf: int, copy_version) -> Optional[ReasoningEvent]
```

只校验种子节点的继承链冲突。

---

## 五、Step 2 — 复制克隆 详细

### 5.1 职责

对 Step 0 产出的所有路径节点和边，在**副本空间**中创建对应副本。输入来自 Step 0 的 `path_nodes` + `path_edges`。

### 5.2 三阶段流程

```
阶段 1: 收集端点（从边出发）
  for each edge_info in path_edges:
    ├─ 取 orig_edge_sf = edge_info["snowflake_id"]
    ├─ 通过 get_edge_by_snowflake_id(orig_edge_sf) 查原始边
    │    └─ 查不到(none) → 跳过（边已被删除 or 是副本边）
    └─ 收集:
         endpoint_sfs.add(source_sf)
         endpoint_sfs.add(target_sf)

阶段 2: 确定实例数并克隆节点
  for each nsf in endpoint_sfs:
    ├─ multi=true → 预查询数据源，按结果行数决定实例数
    │    ├─ 成功且有结果 → clone_node_multi（一行一副本，写入对应行）
    │    └─ 种子需 init_node_props / 查询失败或空结果 → 先克隆单副本，Step 3 再查询
    ├─ follow=true 且上游多实例 → 下游 clone_node_replicate 对应份数
    └─ 其余节点 → clone_node 单副本
  每份副本分配独立 snowflake_id，写入 copy_version/source_id/copy_state
  init_node_props 在克隆后覆盖种子第一副本（None 不覆盖）

阶段 3: 逐边克隆
  for each edge_info in path_edges:
    ├─ 去重: 已克隆过的边 snowflake_id 不再克隆
    ├─ 通过 get_edge_by_snowflake_id(orig_edge_sf) 查原始边
    ├─ 两端副本按索引一一对应，数量取两端实例数较小值
    ├─ 每对副本 → clone_edge(src_copy_sf, tgt_copy_sf, rel_type, rel_props):
    │    · 写 copy_version + source_id = 原始边 snowflake_id
    │    · 写 copy_state = "02"（已推理，克隆边默认通过）
    │    · 写 create_time / update_time
    │    · 去重: 同两端+同类型+同 copy_version 不重复建
    └─ 任一端不存在 → 跳过该边
```

### 5.3 clone_node 内部细节

```python
clone_node(original_sf, copy_version):
  ① get_node(original_sf)  →  拿原始节点 labels + props
  ② get_clone_snowflake_id_by_source_id(copy_version, original_sf)
     → 已有副本 → 直接返回已有副本的 snowflake_id
  ③ 构造副本 props:
     · snowflake_id = SnowflakeGenerator.next_id()  ← 新 ID
     · copy_version = copy_version
     · source_id = original_sf
     · copy_state = "00"
     · validationType = "0"
     · description / llm_message / precondition_msg / precondition
       / precondition_val / execution / execution_val / execution_msg
       / impacted_by / ds_node_cnt → 全部 setdefault("")
  ④ CREATE (n:labels) SET n = props
  ⑤ 返回新 snowflake_id
```

### 5.4 clone_edge 内部细节

```python
clone_edge(src_sf, tgt_sf, rel_type, rel_props, source_id, copy_version):
  ① 构造副本边 props:
     · create_time / update_time = DateUtils.now()
     · source_id = 原始边 snowflake_id（如果传了）
     · copy_version = copy_version
     · copy_state = "02"（已推理，克隆边默认通过）
  ② 去重检查:
     MATCH (a)-[r:rel_type]->(b)
     WHERE a.snowflake_id=$src AND b.snowflake_id=$tgt
       AND a.copy_version=$cv AND b.copy_version=$cv
     → 已存在 → CREATE 改为 SET r += props（覆盖更新不重复建）
  ③ 不存在 → CREATE (a)-[r:rel_type]->(b) SET r = props
```

### 5.5 关键设计决策

| 决策 | 原因 |
|------|------|
| 副本节点分配独立 snowflake_id | 物理隔离，删除副本不会误删原始节点 |
| `source_id` 追溯原始 | 副本→原始定位全靠 `source_id`，不依赖内存映射 |
| 克隆边默认 `copy_state="02"` | Step 3 只推理节点，边已被克隆视为"就绪" |
| 克隆失败不阻断（try/except: pass） | 宽容执行，少一两个节点不影响整体 |
| 以边为中心而非节点为中心 | 边决定了推理方向，节点没有边就无从推理 |

---

## 六、Step 3 — 推理返回 详细

### 6.1 整体流程

```
推理初始化（_init_inference）
  → 副本空间所有非 M_EXCEPTION 节点: reset 为 00
  → M_EXCEPTION 节点: 保持 04
  → 所有副本边: reset 为 00
  → 清空 impact/execution/precondition 等中间字段

遍历 edge_chain（Step 0 产出的边 snowflake_id 列表）:
  for idx, orig_edge_sf in enumerate(edge_chain):

    ① 定位副本边
       ├─ get_edge_by_snowflake_id(orig_edge_sf) → 拿原始边的 source_sf + target_sf
       ├─ get_clone_snowflake_id_by_source_id(copy_version, source_sf) → src_sf
       ├─ get_clone_snowflake_id_by_source_id(copy_version, target_sf) → tgt_sf
       └─ 查副本空间对应边（按两端+类型+copy_version定位）

    ② 节点处理 (内联在 chain_step2_reason 的 recurse 中)
       ├─ Gate 0: 状态检查（死节点判定）
       │    └─ copy_state=04（死节点）→ 跳过 ①②③ 所有函数，仅递归下游
       ├─ ① precondition 校验（不通过/DSL报错 → 级联阻断后继续遍历下游，不中断）
       ├─ ② db_dynamic_source 裂变（SQL报错/空数据 → 宽容不裂变）
       └─ ③ execution 执行（死节点不执行）

    ③ 递归下游
       ├─ 沿原始出边建副本边
       └─ 递归目标节点（作为新源节点重新走 ①②③）

    ④ 产出 edge_card
       └─ {source, relation, target, status, blocked_by}
```

### 6.2 Gate 0 — 状态检查（死节点判定）

推理前先检查源节点的 `copy_state`。**阻断（`04`）= 死节点**，不执行任何函数（precondition/db_dynamic_source/execution），但继续递归下游产「被阻断」边卡片，**不中断推理**：

| copy_state | 含义 | 处理 |
|:----------:|------|------|
| `00` 待推理 | 活节点 | ✅ 进入推理（precondition 判断合法性） |
| `02` 已推理 | 活节点 | ✅ 进入推理（允许重推理） |
| `04` 阻断 | 死节点 | 跳过 precondition/db_dynamic_source/execution，仅递归下游产 BLOCKED 卡片 |

> **⚠️ 类型陷阱**：`copy_state` 在 Memgraph 里存的是字符串（`"04"`/`"02"`），但 `graph_ops._auto_props()` 会把纯数字字符串转成 int（`"04"` → `4`）。Gate 0 判断死节点时**必须 `str().zfill(2)` 补前导零**，否则 `str(4) == "4"`（丢前导零）导致 `"4" != "04"` 恒为 False，死节点会被误判为活节点、推演成「通过」。正确写法：`str(props.get("copy_state")).zfill(2) == INFERENCE_STATE_BLOCKED`。

### 6.3 ①③⑤ — condition / precondition 校验逻辑

所有校验（节点 precondition、边 condition）走同一套逻辑，`_execWithRetry` 统一入口：

```
读 expression 字段（precondition / condition）
  │
  ├─ expression 为空 or None → 跳过校验，视为通过
  │
  ├─ _execWithRetry(expr, node_sf, copy_props, copy_version)
  │    │
  │    ├─ 特殊本体 → handler.execute()
  │    └─ 普通本体 → DSL 求值
  │
  └─ 结果判定 (_truthy):
       ├─ None    → 表达式为空 → True（通过）
       ├─ True/False → 原值
       ├─ "DSL_ERR:..." → False（阻断）
       ├─ "false" → False
       └─ 其他字符串 → True
```

**三种结果的处理**：

| 结果 | 语义 | 处理 |
|------|------|------|
| `False`（含 DSL 报错） | 不通过 | `_cascade_block`: 自身+下游 copy_state=04, 级联阻断；**阻断后继续遍历下游，不中断推理** |
| `True` | 通过 | 写 precondition_val/condition_val + precondition_msg/condition_msg |

### 6.4 ②④⑥ — execution 执行逻辑

```
读 execution 字段
  │
  ├─ execution 为空 or None → 跳过执行
  │
  ├─ _execWithRetry(expr, node_sf, copy_props, copy_version)
  │    │
  │    ├─ ① iscoroutinefunction 检查
  │    │      └─ 是 → await
  │    │      └─ 否 → 直接调用
  │    │
  │    ├─ ② 本体类型检查
  │    │      └─ SpecialOntoRegistry.has(ont_type)?
  │    │           ├─ 是 → handler.execute(expr, nodeSf, nodeProps, copyVersion)
  │    │           │        └─ 自定义逻辑（HTTP / 工作流 / MQ / ...）
  │    │           └─ 否 → 走 DSL
  │    │
  │    ├─ ③ DSL 引用节点缺失克隆 (_cloneMissingNodes)
  │    │      └─ 扫描 $n(#ID)/$n('name') → 副本空间没有 → 自动克隆
  │    │
  │    ├─ ④ DSL 求值 (lang_classifier.execute)
  │    │      └─ 语言识别 → 路由到对应执行器 → DSLResult{val, msg}
  │    │
  │    └─ ⑤ 宽容兜底
  │           └─ 任何异常 → DSLResult(val=False, msg="DSL_ERR: ...")
  │
  └─ 写 execution_val / execution_msg 到节点/边属性
```

**② 和 ④ 的区别**：② 的 handler 可以是**完全不用 DSL 的**（如 HTTP 调用），④ 的 DSL 求值是默认路径。两者返回结果统一为 `{val, msg}` 格式。

### 6.5 级联阻断 `_cascade_block`

precondition 不通过时触发级联阻断：

```
_cascade_block(copy_version, copy_sf, memory_props):

  ① 确定阻断深度
     ds_node_cnt = memory_props.get("ds_node_cnt") or 5

  ② 收集下游链
     walk_inference_chain_in_copy(copy_version, copy_sf, downstream, visited, max_depth=ds_node_cnt)
     → BFS 沿出边收集可达节点

  ③ 逐节点阻断
     下游链 i=0（阻断源自身）:
       copy_state = "04"
       impacted_by = "自检: ... 被阻断"
     下游链 i>0（被级联节点）:
       copy_state = "04"
       impacted_by = "由于受到了 XX 的阻断影响，结果是 XX 阻断，被级联阻断"

  ④ 阻断下游边
     每个被阻断节点的所有出边:
       copy_state = "04"
```

**特殊本体类型的级联行为**：某些特殊类型（如 M_EXCEPTION）被级联时设的状态不是 `04`（阻断）而是 `06`（待触发），表示"被上游事件唤醒，等待触发"。这个差异由 `special_onto_handler.py` 中 handler 的 `cascade_state` 控制。

### 6.6 impact 字段机制

推理过程中每个节点维护两个 impact 字段，记录推理影响：

| 字段 | 含义 | 写入时机 |
|------|------|---------|
| `impact_oneself` | 自身行为日志 | precondition/execution 执行后 |
| `impacted_by` | 受到上游影响的日志 | 上游 precondition/execution 引用本节点时 |

**写入方式**：先写内存（`_addImpact` 追加到 `memory_props`），节点处理完后统一刷 DB（`_flushImpactFields`）。避免分步写 DB。

**impact 消息模板**（`reasoning_msg_templates.py`）：

| 场景 | 模板 |
|------|------|
| precondition 通过 | `自检: <msg> 通过` |
| precondition 不通过 | `自检: <msg> 被阻断` |
| execution 执行 | `执行: <msg> 成立` |
| 被级联阻断 | `由于受到了<blockerName>的阻断影响，结果是<blockerName>阻断，被级联阻断` |
| 被外部引用 | `被<sourceName>引用，<actionType>: <msg>` |

### 6.7 edge_card 输出格式

```python
{
    "source": {
        "snowflake_id": "869266704004419584",
        "name": "火力发电厂",
        "description": "...",
        "impact_oneself": "自检: ... 通过",
        "impacted_by": "",
        "precondition_msg": "...",
        "execution_msg": "...",
        "copy_state": "02",
        "copy_version": "abc123"
    },
    "relation": {
        "snowflake_id": "869266704004419601",
        "name": "触发",
        "rel_type": "R_TRIGGERS",
        "relation_name": "触发",
        "description": "...",
        "impacted_by": "",
        "condition_msg": "...",
        "execution_msg": "...",
        "copy_state": "02"
    },
    "target": {
        # 同 source 结构
    },
    "status": "02",      # "02"=通过 / "04"=阻断
    "blocked_by": ""     # 阻断原因（status=04 时有值）
}
```

---

## 七、执行逻辑 — 普通本体 vs 特殊本体

### 7.1 普通本体（默认）

```
execution 字段 → DSL 字符串
  → lang_classifier 识别语言 → 路由到执行器
    ├─ simple_expr:     "key > N" / "hasProperty:key"
    ├─ execute.py:      "$.attr(...).filter(...)"（链式语法）
    ├─ logic_expr.py:   "A AND B OR C"（复合表达式）
    ├─ rdfs/owl2/swrl/sh/rule/func:  → 各自 converter
    └─ cypher:          → graph_ops.run_cypher()
  → 返回 DSLResult {val, msg}
```

### 7.2 特殊本体（策略模式）

某些本体的 `execution` **不是 DSL 表达式**，而是其他类型的定义：

| 本体类型 | execution 存什么 | 应该怎么执行 |
|----------|-----------------|-------------|
| M_EXCEPTION | 异常补偿 DSL | 等上游事件触发后才执行 |
| M_API_ONTO（示例） | `{"method":"POST","url":"http://..."}` | 发起 HTTP 调用 |
| M_WORKFLOW（示例） | 工作流定义 JSON | 调工作流引擎启动 |

**解决方案**：策略模式 — `special_onto_handler.py`

```
_execWithRetry 内部:

  ont_type = copy_props.get("ont_type")

  if SpecialOntoRegistry.has(ont_type):
      handler = SpecialOntoRegistry.get(ont_type)
      r = await handler.execute(expr, nodeSf, nodeProps, copyVersion)
      return DSLResult(val=r.val, msg=r.msg)

  // 否则走默认 DSL ...
```

**扩展新类型**：

```python
class ApiOntoHandler(SpecialOntoHandler):
    ont_type = "M_API_ONTO"
    desc = "自定义接口"

    async def execute(self, expr, nodeSf, nodeProps, copyVersion):
        cfg = json.loads(expr)
        async with aiohttp.ClientSession() as s:
            async with s.request(cfg["method"], cfg["url"]) as resp:
                return ExecuteResult(val=resp.status < 400, msg=f"HTTP {resp.status}")

SpecialOntoRegistry.register(ApiOntoHandler())
```

---

## 八、状态体系

### 8.1 完整状态码

| 编码 | 常量 | 中文名 | 含义 | 谁设 |
|:----:|------|--------|------|------|
| `00` | `STATUS_DEFAULT` | 待推理 | 副本节点刚创建/刚重置 | Step 2 克隆 / Step 3 _init |
| `01` | `STATUS_RUNNING` | 推理中 | 推理正在进行 | （当前未使用） |
| `02` | `STATUS_DONE` | 已推理 | 推理通过 | Step 3 全部通过后 |
| `03` | `STATUS_DELETED` | 已删除 | 软删除 | 清理 / 删除操作 |
| `04` | `STATUS_BLOCKED` | 阻断 | precondition 失败 / 级联阻断 | `_cascade_block` |
| `06` | `STATUS_READY_TRIGGER` | 待触发 | 异常被上游事件唤醒 | M_EXCEPTION handler |
| `07` | `STATUS_TRIGGERING` | 触发中 | 触发执行中 | （预留） |
| `08` | `STATUS_TRIGGERED` | 已触发 | 触发执行完毕 | （预留） |
| `09` | `STATUS_TRIGGER_FAILED` | 触发失败 | 触发执行失败 | （预留） |

### 8.2 状态在管线中的流转

```
Step 2 (clone_node)         → copy_state = "00"

Step 3 (_init_inference):
  普通节点（非 M_EXCEPTION）  → reset → "00"
  M_EXCEPTION                 → reset → "04"（保持阻断）

Step 3 (Gate 0):
  copy_state = "04"  → 死节点：跳过 precondition/db_dynamic_source/execution，仅递归下游产 BLOCKED 卡片（不中断）

Step 3 (precondition):
  True  → 继续
  False → _cascade_block:
            自身: "04"
            下游普通节点: "04"
            下游 M_EXCEPTION: "06"（待触发）
          → 阻断后继续遍历下游（不中断推理）

Step 3 (全部通过):
  copy_state → "02"

M_EXCEPTION 特殊流转:
  "04"(阻断) ──上游事件触发──→ "06"(待触发)
  "06"(待触发) ──触发执行──→ "08"(已触发)
```

---

## 九、DSL 执行引擎

### 9.1 语言识别 → 路由

```
lang_classifier.classify(expr)
  │
  ├─ 含 "rdfs:"  → rdfs_converter
  ├─ 含 "owl2:"  → owl2_converter
  ├─ 含 "swrl:"  → swrl_converter
  ├─ 含 "sh:"    → shacl_converter
  ├─ 含 "rule:"  → rule_converter
  ├─ 含 "func:"  → func_converter
  ├─ 含 "cypher:" → graph_ops.run_cypher
  ├─ 含 "$"      → logic_expr.evaluate（链式 + 复合表达式）
  └─ 否则        → simple_expr.evaluate（简单表达式）
```

### 9.2 链式语法（OntoL DSL）

```
$.attr("key")             → 取属性值
$.attr("key") > N         → 数值比较
$.has("key")              → 属性是否存在
$.attr("key").contains("a,b") → 属性值包含任一关键词（逗号分隔 OR）

AND / OR 组合:
  $.attr("a") > 10 AND $.attr("b").contains("x,y")
  空格包围，AND 优先级高于 OR，只认纯大写/纯小写

$n(#ID)                   → 引用其他节点（按 snowflake_id）
$n('name')                → 引用其他节点（按 name）

链上阻断: 任何一步返回 False → 后续方法全跳过
```

### 9.3 类型自动转换

图数据库存储的值全为字符串，但比较运算需要数值类型。三层转换兜底：

| 层 | 函数 | 说明 |
|----|------|------|
| graph_ops | `_auto_props()` | 所有返回 props 的函数出口统一转换 |
| simple_expr | `evaluate()` | `key > N` 比较时 `float(a)` 转换 |
| execute.py | `_auto_number()` | `.attr("key")` 取属性值后转换 |

```python
"740"   → 740    (int)
"3.14"  → 3.14   (float)
"-500"  → -500   (int)
"1e-3"  → 0.001  (float)
"20#"   → "20#"  (str, 含非数字字符)
```

---

## 十、数据流 & 模块交互

### 10.1 全链路数据流

```
PathFinder (Step 0)
  └─ 查询原图 → {nodes: [{snowflake_id, labels}], edges: [{snowflake_id, type, source_sf, target_sf}]}

chain_step0_check (Step 1)
  └─ 输入 path_edges → 提取端点 → 逐个查原始节点 → 继承冲突校验

chain_clone_and_relink (Step 2)
  └─ 输入 path_nodes + path_edges → 查原始节点/边 → 写副本空间

_init_inference (Step 3 初始化)
  └─ 副本空间 Cypher SET → 重置状态 + 清空中间字段

chain_step2_reason (Step 3 推理)
  └─ 输入 edge_chain → 查副本节点/边 → DSL 执行 → 写回副本
```

### 10.2 模块依赖图

```
special_onto_handler.py  ← 独立模块，不依赖其他推理模块
        ↑
step3_reason.py  →  _execWithRetry 中调 SpecialOntoRegistry
        ↑
        │  依赖 graph_ops.py（底层图操作）
        │  依赖 lang_classifier（DSL 执行）
        │  依赖 reasoning_msg_templates（消息模板）
        │
engine_sandbox_wargame.py  →  调用 step0/1/2/3
engine_api_chat.py          →  调用 step0/1/2/3 的 filter_engine 版
```

### 10.3 关键交互时序

```
用户点"推演"
  → walk_edge_chain_by_mode(copy_version, cope_mode, init_node_id, ..., init_node_props)
      │
      ├─ ① clear_cope_nodes(copy_version) → DETACH DELETE 旧副本
      │
      ├─ ② PathFinder.shortestPath / fullChainPath / ... → 寻路
      │      └─ 返回 path_nodes + path_edges
      │
      ├─ ③ chain_step0_check(seed_sf, copy_version) → 公理校验
      │      └─ 阻断 → return（终止）
      │
      ├─ ④ chain_clone_and_relink(path_nodes, path_edges, copy_version, init_node_props)
      │      └─ 克隆节点 + 建边 → 副本空间就绪；有 init_node_props 则覆盖种子副本节点（无值不赋）
      │
      └─ ⑤ chain_step2_reason(seed_copy_sf, copy_version, confidence, edge_chain)
             └─ 逐边推理 → SSE yield edge_card
```

---

## 十一、容错 & 边界

### 11.1 宽容执行原则

| 场景 | 处理方式 |
|------|---------|
| 节点没有 precondition 字段 | `props.get("precondition")` → None → 跳过校验 |
| DSL 执行报错 | `DSLResult(val=False, msg="DSL_ERR: ...")` → 不抛异常 |
| 克隆失败 | `try: clone_node() except: pass` → 宽容跳过 |
| 边查不到 | `get_edge_by_snowflake_id` 返回 None → 跳过该边 |
| 副本定位失败 | `get_clone_by_source_id` 返回 None → return error event |
| 图连接中断 | `get_driver()` 抛异常 → 外层 catch → 日志 error → 终止 |

### 11.2 禁止行为

- ❌ 推理失败抛异常中断 SSE 流 — 应返回 error event 继续
- ❌ 直接操作原始图数据 — 一切走副本空间
- ❌ 绕过 graph_ops 自写裸 Cypher — 应通过 graph_ops 函数
- ❌ 用 `id(n)` / `id(r)` 原生 ID — 应用 `snowflake_id`
- ❌ 在各模块硬编码状态值 — 应用 `copy_data_status_const` 常量
- ❌ 交叉引用：step3 不该调 step0/1/2 的函数，反向也不行

---

## 十二、模块清单

| 文件 | 行数 | 职责 |
|------|:--:|------|
| `engine.py` | ~70 | `ReasoningEvent` 类型 + `_init_inference` 共用初始化 |
| `step0_find_path.py` | ~180 | PathFinder + filterPath + filterPathByLambda |
| `step1_check.py` | ~70 | 公理校验：收集端点 → 继承冲突检查 |
| `step2_clone.py` | ~90 | 边中心克隆：收集端点 → 克隆节点 → 建边 |
| `step3_reason.py` | ~400 | 裂变遍历推理：precondition/db_dynamic_source/execution/递归下游 + _execWithRetry + _cascade_block |
| `engine_sandbox_wargame.py` | ~780 | PathFinder 类(5种寻路) + walk_edge_chain_by_mode + re_infer_cope |
| `engine_api_chat.py` | ~100 | Chat Agent 入口 filter_engine（过滤→推理） |
| `special_onto_handler.py` | ~120 | ExecuteResult + SpecialOntoHandler + SpecialOntoRegistry |
| `graph_ops.py` | ~600 | 底层原子操作：查/克隆/属性读写/Cypher 执行 |
| `reasoning_msg_templates.py` | ~80 | impact 消息模板（impactOneself / impactedBy / impactedByCascade） |
| `REASONING_LOGIC.md` | ~280 | 固定边链英文逻辑文档 |
| `SPECIAL_ONTO_LOGIC.md` | ~ | 本文档 — 推理机整体中文逻辑说明 |
