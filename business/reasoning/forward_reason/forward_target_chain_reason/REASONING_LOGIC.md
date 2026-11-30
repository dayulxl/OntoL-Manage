# 固定边链推理机 — 逻辑文档

> 最后更新: 2026-08-22

---

## 一、架构总览

固定边链推理机的核心职责：**对 Step 0 寻路返回的路径，按四步流水线执行推理**。全部操作在副本空间（沙盒）执行，不触碰原始图数据。

```
Step 0: 寻路          — PathFinder：最短路径 / 权重最优路径 / 下游遍历
  → 产出 path_nodes + path_edges
         │
         ▼
engine.py → walk_edge_chain(path_nodes, path_edges, copy_version):
  Step 1: 检查数据公理 — 种子节点前置校验（precondition）
  Step 2: 复制克隆     — 以边为中心克隆路径节点 + 建副本边
  Step 3: 推理返回     — DFS 裂变遍历推理（递归下游）
```

### 数据流

```
PathFinder (Step 0)
  output: {nodes: [{snowflake_id, ...}], edges: [{snowflake_id, type, source_snowflake_id, target_snowflake_id}, ...]}
           │
           ├── path_nodes → Step 1 (提取种子=第一个节点) → Step 2 (以边为中心克隆节点)
           │
           └── path_edges → Step 2 (建副本边) → Step 3 (DFS 裂变遍历推理)
```

| 步 | 文件 | 输入 | 职责 |
|----|------|------|------|
| 0 | `step0_find_path.py` | startNodeId, endNodeId / edgeType | 三类寻路，产出 path_nodes + path_edges |
| 1 | `step1_check.py` | 种子节点 snowflake_id | 校验种子 precondition，不合法则全停 |
| 2 | `step2_clone.py` | path_nodes + path_edges | 以边为中心：收集端点 → 定实例数 → follow级联 → 克隆节点 → 建副本边 |
| 3 | `step3_reason.py` | 起点副本 sf + edge_chain | DFS 裂变遍历：源 precondition → db_dynamic_source → exec → 递归下游 |

与主推理机 (forward_all_chain_reason_by_node) 的区别：

| 维度 | 主推理机 | 固定边链推理机 |
|------|---------|--------------|
| 寻路 | BFS 下游 7 层 | Step 0 精确寻路 |
| 克隆范围 | BFS 下游所有节点 | 只克隆路径上的节点（以边为中心） |
| 推理方式 | BFS 展开所有出边 | DFS 沿原始边递归裂变遍历 |
| 适用场景 | 全量推理 | 指定路径推理 |

---

## 二、Step 0 — 寻路 (PathFinder)

### 2.1 职责

提供三类寻路能力，产出 Step 2 克隆和 Step 3 推理所需的节点和边：

| 函数 | 输入 | 输出 | 场景 |
|------|------|------|------|
| `shortestPath(start, end)` | 起始+目标 snowflake_id | 最短路径上的 nodes + edges + path_length | 已知起点终点，求最优路径 |
| `weightedPath(start, end, mode)` | 起始+目标 + 权重模式 | 权重最优路径 + total_weight | 边有 weight_value，按权重选路 |
| `fullChainPath(start, edgeType)` | 起始 + 初始边类型 | 全链路节点+边 + max_depth | 初始边一跳 → BFS 层级展开所有出边（不限类型），不推理仅收集 |

### 2.2 返回格式

```python
# PathFinder 统一返回格式
{
    "nodes": [
        {"snowflake_id": 869266704004419584, "labels": ["M_ENTITY"], "element_id": "..."},
        ...
    ],
    "edges": [
        {"snowflake_id": 869266704004419585, "type": "R_CONTAINS",
         "source_snowflake_id": 869266704004419584,
         "target_snowflake_id": 869266704004419586},
        ...
    ],
    "path_length": 3,  # shortestPath / weightedPath
    # 或 "max_depth": 3  # downstreamPath
}
```

### 2.3 统一校验

- `shortestPath` / `weightedPath` — 起始节点和目标节点都不能为空/0
- `fullChainPath` — 起始节点不能为空（边类型可选，空则不限初始边）
- 所有查询过滤 `copy_version IS NULL OR copy_version = ''`（只查原始图）

### 2.4 关键设计

- **搜索深度上限**：`_MAX_SEARCH_DEPTH = 10`（防止大图遍历爆炸）
- **候选路径上限**：`_MAX_CANDIDATE_PATHS = 200`（weightedPath 枚举用）
- **返回去重**：节点按 snowflake_id 去重，边按 snowflake_id/element_id 去重

---

## 三、Step 1 — 检查数据公理 (chain_step0_check)

### 3.1 职责

校验路径种子节点（path_nodes[0]）的 `precondition`。逻辑与主推理机 step0_check 一致。

### 3.2 流程

```
种子节点 snowflake_id（来自 path_nodes[0]）
  ├─ 副本已存在 → 在副本节点上执行 precondition → 不合法则设 copy_state=04，返回阻断事件
  └─ 副本不存在 → 在原始节点上内存执行 precondition → 不合法则阻断，不进入 Step 2
```

### 3.3 阻断规则

- `precondition_val` 为 `False` 或 `"false"` 或 `"DSL_ERR:..."` → 阻断
- 阻断后不进入 Step 2/3，整个推理停止

---

## 四、Step 2 — 复制克隆 (chain_clone_and_relink)

### 4.1 职责

对 Step 0 寻路返回的**所有路径节点和边**执行克隆。输入来自 Step 0 的 `path_nodes` + `path_edges`，不再依赖 seed_id。

### 4.2 流程（以边为中心，6 步）

```
① 收集唯一端点 + 边信息（以边为中心）
  遍历 path_edges → 提取每条边 (source_sf, target_sf, rel_type, rel_props, edge_sf) → 端点按 snowflake_id 去重

② 确定实例数（multi）+ follow 标记
  每个端点节点解析 db_dynamic_source.multi_instance：
    multi=true → 查数据源行数决定实例数（行数 0 退化为 1）
    否则实例数 = 1

③ follow 级联传播实例数
  迭代传播：follow=true 且上游实例数 > 1 → 下游同步实例数（直到稳定）

④ 克隆所有节点（按实例数）
  multi 节点且预查询成功 → clone_node_multi（复用预查询结果，按行克隆并映射）
  种子运行时赋值或预查询失败/空结果 → 先保留单副本，Step 3 再查询
  follow 下游（实例数 > 1）→ clone_node_replicate（复制 N 份）
  普通节点 → clone_node（单克隆）

⑤ 覆盖初始节点属性（可选）
  若有 init_node_props，定位种子副本节点（第一实例）→ update_node_props 覆盖（内部过滤 None，无值不赋）

⑥ 逐边克隆（一一对应 src[i]→tgt[i]）
  遍历边，实例数取两端最小值 → 逐对建副本边（source_id=原始边 snowflake_id）
```

### 4.3 版本演进

输入格式由旧版 `seed_id + edge_chain` 演进为 `path_nodes + path_edges`（Step 0 产出）。

### 4.4 副本定位

- 副本节点：`MATCH (n) WHERE n.copy_version=$cv AND n.source_id=$sid`
- 副本边：`source_id` = 原始边的 snowflake_id
- 所有定位通过图数据库查询，不依赖内存映射

---

## 五、Step 3 — 推理返回 (chain_step2_reason)

### 5.1 职责

沿原始边 DFS 递归裂变遍历推理，不 BFS 展开所有出边。

### 5.2 推理顺序

```
推理初始化（重置 inference_state）
  → 沿原始边 DFS 递归裂变遍历（recurse）：
      ① 源节点 precondition → 不通过 / DSL 报错 → 级联阻断(04)
      ② db_dynamic_source 动态裂变 → SQL 报错/查询空数据 → 宽容：不裂变保留单节点，impact_oneself 说明
      ③ 源节点 execution（仅 precondition 通过时执行）
      ④ 递归下游：沿原始出边建副本边 → 递归目标节点（作为新源节点重新走 ①~③）
  → 🎯 每跳产一张 edge_card
```

### 5.3 与主推理机的区别

| 维度 | 主推理机 | 固定边链 |
|------|---------|---------|
| 遍历方式 | BFS 层级展开，所有出边 | DFS 沿原始边递归裂变遍历 |
| 边去重 | visited_edges set | 沿原始边递归，无显式去重 |
| 节点去重 | 不做去重（同一节点可被多条路径计算） | 非 multi 节点去重，multi 节点不去重 |

### 5.4 db_dynamic_source 动态裂变与宽容处理 🆕

`db_dynamic_source` 负责校验**其他系统数据**的合法性（通过 SQL 查外部库），与 `precondition` 校验**节点自身**合法性职责独立、互不覆盖。两者校验结果不冲突——节点自身合法（`precondition_val="true"`）+ 外部数据不合法（`db_dynamic_source` 空/报错）可并存。

| 查询结果 | 处理 | impact_oneself 说明 |
|---------|------|---------------------|
| 返回 N 行数据 | 映射到副本属性（multi 节点裂变 N 份） | — |
| 返回空数据 | 宽容：不裂变，保留单节点，继续 execution + 递归下游 | 由于自检，原因是 db_dynamic_source 未查询到数据，导致了未裂变 |
| SQL 执行报错 | 宽容：不裂变，保留单节点，继续 execution + 递归下游 | 由于自检，原因是 db_dynamic_source SQL报错，导致了未裂变 |

- **空数据**：`_query_dynamic_source` 返回空 rows → `dynamic_replicate_node` 抛 `GraphQueryError`（= `InfrastructureError`）
- **SQL 报错**：`execute_datasource_query` 抛异常（`ValueError` / 驱动异常）
- **宽容处理**：不阻断、不级联下游，`copies` 退化为单节点，`impact_oneself` 记录「未裂变」说明，节点继续执行 execution + 递归下游
- **无配置**（`db_dynamic_source` 空或 `db_code` 为空）→ 正常返回自身，无说明；省略 `query` 时使用节点 `db_sim` 查询表数据
- **取数配置**：`db_source.query` 与节点 `db_sim` 互斥。`query` 可用 `:字段名` 绑定当前节点属性；省略 `query` 时，`db_sim` JSON 的 `table` 指定表，其余键值组成等值条件。`db_name` 指定数据库，不指定表。
- **结果写入**：提供 `props` 时按 `{节点属性名: 结果列名}` 映射，显式 `{}` 不写结果列；省略 `props` 时，结果列自动成为同名动态属性。两种方式均不能覆盖内部字段，结果同时写入 `ontoL_db_dynamic_source_val`。
- **查询时机**：Step 2 的多实例预查询成功后，首次 Step 3 可复用已映射的副本行；需要运行时种子值或预查询失败时，Step 3 用副本当前属性查询并裂变。再次推理重新查询；`follow=true` 时运行时新增实例也连接对应下游副本。

---

## 六、入口 & 调用

```python
# 完整四步流程
engine = ChainReasoningEngine(registry=RuleRegistry.with_defaults(), confidence_threshold=0.5)
async for event in engine.walk_edge_chain(
    path_nodes=path["nodes"],   # Step 0 产出
    path_edges=path["edges"],   # Step 0 产出
    copy_version="my_copy_001",
    rules=None,                 # None=全部启用
):
    yield event
```

**参数**：

| 参数 | 类型 | 说明 |
|------|------|------|
| path_nodes | list[dict] | Step 0 返回的路径节点，第一个为种子 |
| path_edges | list[dict] | Step 0 返回的路径边 |
| copy_version | str | 副本版本号（推理沙盒） |
| rules | list[str] \| None | 启用的规则名列表，None=全部启用 |
| init_node_props | dict \| None | 初始节点属性覆盖（属性名→值），克隆后覆盖到种子副本节点，无值不赋 |

**兼容旧 API**：如果只有 `edge_chain`（边 sf 列表），使用 `build_path_from_edge_chain` 转换：

```python
from business.reasoning.forward_reason.forward_target_chain_reason import ChainReasoningEngine, build_path_from_edge_chain

# 兼容旧 edge_chain 格式
path_nodes, path_edges = await build_path_from_edge_chain(edge_chain)
async for event in engine.walk_edge_chain(path_nodes, path_edges, copy_version):
    yield event
```

---

## 七、Step 0 与 Step 1~3 的关系

Step 0（寻路）和 Step 1~3（推理）是**数据流耦合**的：

- Step 0 产出 `{nodes, edges}` → Step 1 取 nodes[0] 作为种子 → Step 2 克隆全部 nodes+edges → Step 3 沿 edges 推理
- 典型用法：

```python
# Step 0: 寻路
pf = PathFinder()
path = await pf.shortestPath(start_id, end_id)

# Step 1~3: 推理
engine = ChainReasoningEngine(registry=RuleRegistry())
async for ev in engine.walk_edge_chain(
    path_nodes=path["nodes"],
    path_edges=path["edges"],
    copy_version="cv_001",
):
    yield ev
```

---

## 八、再次推理 (re_infer_cope) 🆕

### 8.1 定位

`re_infer_cope` 是**再次推理**入口 — 不重新寻路、不克隆。仅做副本检查（公理）+ 在已有副本节点上执行 Step 3 推理。

### 8.2 流程

```
已有副本节点（Step 2 产出）
  → re_infer_cope(copy_version, init_node_id, confidence_threshold, edge_chain, init_node_props)
    → chain_step0_check 副本检查（不合法则全停）
    → 按 source_id 定位副本种子节点
    → 覆盖初始节点属性（init_node_props，可选）
    → _init_inference（重置推理状态）
    → chain_step2_reason（沿边链推理）
```

### 8.3 与 walk_edge_chain_by_mode 的区别

| 函数 | 寻路 | 检查公理 | 清除克隆 | 推理 | 适用场景 |
|------|:--:|:--:|:--:|:--:|------|
| `walk_edge_chain_by_mode` | Step 0 | Step 1 | Step 2 | Step 3 | 首次推演，从头构建副本 |
| `re_infer_cope` | — | 副本检查 | — | Step 3 | 修改属性后快速重推理验证 |

### 8.4 关键设计

- **方向已确定**：寻路在前（Step 0），方向（`init_rel_name`）持久化在 `ontol_cope_version_relation` 表，`re_infer_cope` 不重新寻路
- **边链已就绪**：克隆在前（Step 2），副本空间的节点和边已存在，`re_infer_cope` 不重新克隆
- **副本检查**：`chain_step0_check` 副本优先，种子副本不合法则全停
- **初始节点属性对齐**：`init_node_props` 覆盖种子副本节点属性（如 `precondition`），无值不赋，用于前端修改属性后对齐推理
- **只做推理**：`_init_inference` 重置 `inference_state` → `chain_step2_reason` 沿副空间边链递归裂变遍历
- **适用场景**：用户通过 `modify_copy_node` 修改副本节点属性后，点「再次推理」快速验证修改效果
