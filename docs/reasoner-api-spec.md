# 图推理机对外调用说明（供其他系统接入）

> 面向外部系统开发者的图推理机调用文档。约定、参数、接口、返回格式一次讲清。
> 最后更新：2026-08-24

---

## 1. 推理机是什么

图推理机是「初始节点 → 自动寻路 → 克隆到副本空间 → 逐边推理」的四步流水线引擎：

```
Step 0 寻路      ：根据推演模式，从初始节点出发自动找出路径（节点 + 边）
Step 1 公理校验  ：校验路径上所有节点的继承/合法性
Step 2 克隆      ：把路径节点/边克隆到副本空间（不触碰原始图）
Step 3 推理      ：逐节点执行 precondition / execution，产出推理卡片
```

**核心原则**：一切推理在副本空间进行，原始图数据只读、绝不修改。

---

## 2. 前置约定

### 2.1 节点标识

- 节点唯一标识为 `snowflake_id`（Snowflake int64）。
- **接口传参、返回值中的节点 ID 一律用字符串**（`"869266768265351168"`），不要用数字，避免 JS 精度丢失。

### 2.2 节点属性如何传

**节点属性不用你传。** 推理机只接收节点的 `snowflake_id`，属性值由推理机内部到图数据库查询获取。

唯一需要「传属性」的场景是 **初始节点赋值**（可选参数 `init_node_props`）：给种子节点在克隆后覆盖一批属性值，格式为「属性名 → 属性值」字典，传了才覆盖、不传不覆盖。

### 2.3 鉴权

所有 `/api/` 请求需携带 JWT：

```
Authorization: Bearer <token>
```

---

## 3. 核心概念：推演模式（cope_mode）

推理机按 `cope_mode` 决定「传哪些节点参数」，五种模式：

| cope_mode | 模式 | 需要的节点参数 | 中间节点 |
|:---:|------|----------------|:---:|
| `00` | 最短路径 | `init_node_id` + `target_node_id` | 自动 BFS 最短 |
| `01` | 最优（权重） | `init_node_id` + `target_node_id` + `weight_mode` | 自动按权重选 |
| `02` | 全链路 | `init_node_id`（+ 可选 `edge_type`） | BFS 全量下游，无结束节点 |
| `03` | 最小代价 | `init_node_id` + `target_node_id` + `cost_prop` | 自动按代价求和选 |
| `04` | 最大价值 | `init_node_id` + `target_node_id` + `value_prop` | 自动按价值求和选 |

> **没有「中间节点」参数。** 中间路径由寻路引擎自动计算，外部系统只需要给「起点」和（部分模式的）「终点」。

---

## 4. 接口

### 4.1 推演（推荐主入口）

**`POST /api/v1/cope-versions/{cope_id}/infer-by-mode`**

按副本模式完整推理：寻路 → 公理校验 → 克隆 → 推理。

**请求体（JSON）：**

| 字段 | 类型 | 必填 | 说明 |
|------|------|:---:|------|
| `copy_version` | string | ✅ | 副本 ID（URL 中的 `cope_id` 同名） |
| `cope_mode` | string | ✅ | 推演模式 `00`~`04` |
| `init_node_id` | string | ✅ | 初始节点 snowflake_id |
| `target_node_id` | string | 按模式 | 目标节点（`00/01/03/04` 必填） |
| `edge_type` | string | 按模式 | 初始边类型（`02` 全链路可选，如 `R_TRIGGERS`） |
| `weight_mode` | string | — | `highest`/`lowest`（`01` 最优模式） |
| `cost_prop` | string | — | 边属性名（`03` 最小代价） |
| `value_prop` | string | — | 边属性名（`04` 最大价值） |
| `confidence_threshold` | float | — | 置信度阈值，默认 `0.5`，`0`=不校验 |
| `init_node_props` | object | — | 初始节点属性覆盖 dict |

**请求示例（最短路径模式）：**

```json
{
  "copy_version": "a1b2c3d4e5f6...",
  "cope_mode": "00",
  "init_node_id": "869266768265351168",
  "target_node_id": "869266768265351200",
  "confidence_threshold": 0.5
}
```

**请求示例（全链路模式）：**

```json
{
  "copy_version": "a1b2c3d4e5f6...",
  "cope_mode": "02",
  "init_node_id": "869266768265351168",
  "edge_type": "R_TRIGGERS",
  "init_node_props": { "precondition": "$.attr('OP_TEMP_MAX') > 60" }
}
```

---

### 4.2 再次推理（重推理，不重新克隆）

**`POST /api/v1/cope-versions/{cope_id}/re-infer`**

副本已有数据时，跳过克隆，直接在已有副本节点上推理。

**请求体：**

| 字段 | 类型 | 说明 |
|------|------|------|
| `init_node_id` | string | 初始节点 snowflake_id（定位种子副本） |
| `confidence_threshold` | float | 置信度阈值 |
| `edge_chain` | list[int] | 边 snowflake_id 列表（可空） |
| `init_node_props` | object | 初始节点属性覆盖 |

---

### 4.3 重新克隆（只克隆不推演）

**`POST /api/v1/cope-versions/{cope_id}/reclone`**

按副本模式寻路 + 克隆，不做推理。参数同 4.1（无 `confidence_threshold` / `init_node_props`）。

---

### 4.4 简化入口

| 接口 | 说明 |
|------|------|
| `POST /api/v1/reasoning/run` | 全链路模式推理（内部固定 `cope_mode=02`） |
| `POST /api/v1/reasoning/walk-edge-chain` | 固定边链推理（传 `edge_chain` 边 ID 列表） |

---

### 4.5 查询辅助接口

| 接口 | 说明 |
|------|------|
| `GET /api/v1/reasoning/nodes?keyword=xxx&limit=50` | 按 code/name/ont_type 搜索可用起点节点 |
| `GET /api/v1/reasoning/rules` | 获取可用推理规则列表 |

---

## 5. 返回格式（SSE 流式）

所有推理接口返回 `text/event-stream`，每行一条事件：

```
data: {"step": 0, "event": "log", "message": "...", "data": {}}

```

**事件字段：**

| 字段 | 说明 |
|------|------|
| `step` | 步骤编号：0=寻路 / 1=公理校验 / 2=克隆 / 3=推理 |
| `event` | 事件类型（见下表） |
| `message` | 中文人类可读日志 |
| `data` | 结构化附加数据（节点 ID、计数、edge_card 等） |

**事件类型：**

| event | 说明 |
|-------|------|
| `step_start` | 某步骤开始 |
| `log` | 中间日志 |
| `step_end` | 某步骤结束 |
| `edge_card` | 推理卡片（核心产出） |
| `node_done` | 单节点处理完成 |
| `done` | 整体完成 |
| `error` | 出错（message 含错误信息） |

### 5.1 推理卡片（edge_card）格式

`event="edge_card"` 时，`data` 字段为三段式结构：

```json
{
  "source": "869266768265351168",
  "relation": "R_TRIGGERS",
  "target": "869266768265351201",
  "status": "02",
  "blocked_by": ""
}
```

| 字段 | 说明 |
|------|------|
| `source` | 源节点 snowflake_id |
| `relation` | 边类型（R_*） |
| `target` | 目标节点 snowflake_id |
| `status` | `"02"`=通过，`"04"`=阻断 |
| `blocked_by` | 阻断原因（仅 status=`"04"` 时有值） |

---

## 6. 快速上手：最小调用流程

1. 用 `GET /api/v1/reasoning/nodes?keyword=xxx` 拿到初始节点（及目标节点）的 `snowflake_id`。
2. 确定 `cope_mode`，按模式组装 `init_node_id` + `target_node_id`（或 `edge_type`）。
3. 调 `POST /api/v1/cope-versions/{cope_id}/infer-by-mode` 发起推理。
4. 流式读取 SSE 事件，收集 `edge_card` 即为推理结果。

---

## 7. 常见疑问

**Q：传「初始节点 + 行为方向 + 结束节点」就行吗？**

不对。没有「行为方向」参数。实际是两种组合，按 `cope_mode` 二选一：
- 最短/最优/最小代价/最大价值（`00/01/03/04`）：传「初始节点 + 结束节点」。
- 全链路（`02`）：传「初始节点 + 边类型（`edge_type`）」，没有结束节点。

**Q：节点属性要传吗？**

不用。只传 `snowflake_id`，属性由推理机自查。除非要做「初始节点赋值」，才传可选的 `init_node_props`。

**Q：返回里的 status `02`/`04` 是什么意思？**

`02`=该跳推理通过，`04`=阻断（precondition 失败或置信度不足），阻断原因在 `blocked_by`。
