# DeepSeek Harness 调用指南 — OntoL 图能力接口

OntoL 作为**本体产品调试底座**，对外暴露 4 个图能力接口，供 DeepSeek harness 直接调用。

## 基本信息

| 项 | 说明 |
|----|------|
| 基地址 | `http://<host>:8000` |
| 鉴权 | `X-Ontol-API-Key`（服务端配置 `HARNESS_API_KEY`）或有效系统 `Authorization: Bearer <JWT>` |
| 协议 | HTTP + JSON |
| 端口 | 8000 |

## 接口总览

| # | 端点 | 方法 | 功能 |
|---|------|------|------|
| 1 | `/v1/search` | POST | 精准搜图（name/synonym/queryVariant 匹配） |
| 2 | `/v1/fuzzy-search` | POST | 模糊搜图（含匹配节点间关联边） |
| 3 | `/v1/expand` | POST | 从起始节点向下游展开 20 层 |
| 4 | `/v1/reason` | POST | 过滤 → 推理（核心，走 filter_engine） |

## 推荐调用流程

```
search / fuzzy-search   →  拿到起始节点 snowflake_id
        ↓
expand                  →  从起始节点展开，拿到 nodes + edges
        ↓
reason                  →  传入 nodes + edges，执行图推理
```

> ⚠️ **字段命名差异**：`reason` 的 `edges_json` 要求边字段为 `source_snowflake_id` / `target_snowflake_id`。
> `expand` 返回的边字段正好是这个格式，**可直接喂给 `reason`**；
> `search` / `fuzzy-search` 返回的边字段是 `source_sf` / `target_sf`，需先改名才能喂给 `reason`。
> 推荐用 **expand** 拿推理输入数据。

---

## 1. 精准搜图 `POST /v1/search`

**请求**：
```json
{ "keyword": "项目" }
```

**响应**（找到）：
```json
{
  "nodes": [
    { "snowflake_id": "877735030196146176", "name": "项目", "ont_type": "M_ENTITY",
      "labels": ["M_ENTITY"], "properties": { "name": "项目", "ont_type": "M_ENTITY" } }
  ],
  "edges": [
    { "snowflake_id": "877735030200340481", "type": "R_CONTAINS",
      "source_sf": "877735030196146176", "target_sf": "877735030200340480", "properties": {} }
  ]
}
```

**响应**（未找到）：
```json
{ "message": "未找到与 'xxx' 相关的实体。" }
```

## 2. 模糊搜图 `POST /v1/fuzzy-search`

**请求**：同上 `{ "keyword": "..." }`

**响应**：结构与 `search` 一致（`nodes` + `edges`，边字段同样是 `source_sf` / `target_sf`）。

## 3. 下游展开 `POST /v1/expand`

从起始节点向下游展开（最多 20 层，上限 1000 节点），返回可直接喂给 `reason` 的节点+边。

**请求**：
```json
{ "node_id": 877735030196146176 }
```

**响应**：
```json
{
  "nodes": [
    { "snowflake_id": "877735030196146176", "labels": ["M_ENTITY"], "properties": {...} }
  ],
  "edges": [
    { "snowflake_id": "877735030200340481", "type": "R_CONTAINS",
      "source_snowflake_id": "877735030196146176",
      "target_snowflake_id": "877735030200340480",
      "properties": {} }
  ],
  "node_count": 5,
  "edge_count": 5
}
```

## 4. 过滤 → 推理 `POST /v1/reason`（核心）

**请求**（字段全可选，`nodes_json` / `edges_json` 至少一个非空）：

```json
{
  "nodes_json": "[{\"snowflake_id\": 877735030196146176}]",
  "edges_json": "[{\"snowflake_id\": 877735030200340481, \"type\": \"R_CONTAINS\", \"source_snowflake_id\": 877735030196146176, \"target_snowflake_id\": 877735030200340480}]",
  "confidence_threshold": 0.5,
  "node_name": "",
  "node_props_json": "{\"ont_type\": \"M_ENTITY\"}",
  "edge_type": "R_CONTAINS",
  "edge_props_json": "",
  "node_conditions_json": "[{\"field\":\"capacity\",\"op\":\"gt\",\"value\":\"100\"}]",
  "edge_conditions_json": "",
  "pick_mode": "",
  "init_node_props_json": "",
  "copy_version": ""
}
```

### 请求字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| `nodes_json` | string | 节点 JSON 数组（至少含 `snowflake_id`） |
| `edges_json` | string | 边 JSON 数组（`snowflake_id` / `type` / `source_snowflake_id` / `target_snowflake_id`） |
| `confidence_threshold` | float | 置信度阈值 0~1，默认 0.5 |
| `node_name` | string | 按节点 name 子串过滤 |
| `node_props_json` | string | 按节点属性过滤，如 `{"ont_type":"M_ENTITY"}` |
| `edge_type` | string | 只保留该类型边，如 `R_TRIGGERS` |
| `edge_props_json` | string | 按边属性过滤 |
| `node_conditions_json` / `edge_conditions_json` | string | 结构化条件数组，`op`: `eq/ne/gt/gte/lt/lte/contains/in/exists/not_exists`，多条件 AND |
| `pick_mode` | string | 路径优选：`"03"`=最小代价（默认按 `cost` 属性）、`"04"`=最大价值（默认按 `priority` 属性），可 `"03:my_prop"` 指定属性 |
| `init_node_props_json` | string | 初始节点属性覆盖（JSON 属性名→值），克隆后覆盖到种子副本节点，无值不赋 |
| `copy_version` | string | 副本空间 id，**空则自动生成**（filter_engine 内部 new_id） |

### 响应

```json
{
  "ok": true,
  "copy_version": "c6fdf800b95f49cf97a3802d599b601f",
  "log": ["═══ Step 0: 过滤", "...", "═══ Step 3: 推理返回 | ..."],
  "nodes": [],
  "edge_cards": [
    { "source": "...", "relation": "R_CONTAINS", "target": "...", "status": "02", "blocked_by": "..." }
  ],
  "error": null
}
```

| 字段 | 说明 |
|------|------|
| `ok` | 是否推理成功（`error == null`） |
| `copy_version` | 本次推理的副本空间 id（可复用，作为下次 `copy_version` 传入做重推理） |
| `log` | 推理过程日志（Step 0 过滤 → Step 1 公理校验 → Step 2 克隆 → Step 3 链推理） |
| `nodes` | 推理产出的节点数据 |
| `edge_cards` | 推理结果卡片（每条边一张，`status`: `02`=通过 / `04`=阻断） |
| `error` | 错误信息，成功为 `null` |

---

## 完整调用示例（curl）

```bash
# 1. 搜图拿起始节点
curl -X POST http://localhost:8000/v1/search \
  -H "X-Ontol-API-Key: $HARNESS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"keyword":"项目"}'

# 2. 展开拿 nodes + edges（得到 snowflake_id）
curl -X POST http://localhost:8000/v1/expand \
  -H "X-Ontol-API-Key: $HARNESS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"node_id":877735030196146176}'

# 3. 推理（把 expand 的 nodes/edges 填入）
curl -X POST http://localhost:8000/v1/reason \
  -H "X-Ontol-API-Key: $HARNESS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "nodes_json": "[{\"snowflake_id\":877735030196146176}]",
    "edges_json": "[{\"snowflake_id\":877735030200340481,\"type\":\"R_CONTAINS\",\"source_snowflake_id\":877735030196146176,\"target_snowflake_id\":877735030200340480}]"
  }'
```

## 注意事项

1. **snowflake_id 类型**：后端推理内部用 `int`，但 JSON 返回时是**字符串**。请求 `reason` 时 `snowflake_id` 传数字或字符串均可（后端会自动转 int）；`expand` 的 `node_id` 传数字。
2. **推理在副本空间**：每次 `reason` 会在 `copy_version` 副本空间克隆节点再推理，不触碰原始图。`copy_version` 留空会自动生成新副本空间，传已有 `copy_version` 可复用同一副本空间重推理。
3. **鉴权与限流**：外部调用配置独立 `HARNESS_API_KEY` 并发送 `X-Ontol-API-Key`；未配置时仅接受有效系统 Bearer JWT。API 默认每个来源 IP 每分钟最多 60 次请求，可通过 `RATE_LIMIT_PER_MINUTE` 调整。
