# 任务编排画布 — 架构与规范

> 最后更新: 2026-07-26

---

## 零、节点类型常量

| 常量 code | 分组 | 中文标签 | 说明 |
|------|:--:|------|------|
| `start` | `00` 流程控制 | 开始 | 流程起点 |
| `end` | `01` 流程控制 | 结束 | 流程终点 |
| `sourceData` | `02` 数据转换 | 数据源 | 读外部数据源 |
| `filter` | `02` 数据转换 | 过滤 | DSL 条件筛选 |
| `transform` | `02` 数据转换 | 转换/映射 | 字段名映射 |
| `join` | `02` 数据转换 | 合并/Join | 多路数据合并 |
| `aggregate` | `02` 数据转换 | 聚合 | count/sum/avg/max/min |
| `sink` | `02` 数据转换 | 输出 | 写入 Memgraph |
| `agent` | `04` 智能体 | LLM 智能体 | 调 LLM 分析推理 |
| `tool` | `04` 智能体 | 工具调用 | 调外部工具函数 |
| `router` | `04` 智能体 | 条件路由 | DSL 条件分流 |
| `approve` | `04` 智能体 | 人工审批 | 暂停待审批 |

**flowType 分组编码**：`00`=流程控制 `01`=流程控制 `02`=数据转换 `04`=智能体

## 一、核心原则

### 1.1 通用输出 key 规范（强制）

**每个节点执行完成后，引擎层自动包装统一输出 JSON，写入 `ontol_task_node_execution.output_data`，并存到 ctx 上下文传给下游。handler 只需返回 `{msg, status, result}`。**

```json
{
  "id": "n-1-1785005137794",
  "name": "数据源",
  "type": "source",
  "msg": "查询成功，返回 5 条数据",
  "status": 200,
  "result": { ... },
  "_upstream": ["n-0-xxx"]
}
```

| 通用 key | 类型 | 谁写入 | 说明 |
|------|------|:--:|------|
| `id` | string | **引擎** | 节点唯一标识（ReactFlow node.id） |
| `name` | string | **引擎** | 节点显示名称 |
| `type` | string | **引擎** | 节点类型 |
| `msg` | string | **handler** | 节点运行信息（成功/报错/跳过原因） |
| `status` | int | **handler** | 执行状态码（参照 HTTP） |
| `result` | object | **handler** | 业务数据，下游只从这里取数据 |
| `_upstream` | array | **引擎** | 上游节点 ID 列表（执行追踪） |

### 1.2 handler 编写契约（强制）

**所有 handler 只返回 3 个 key，引擎负责补全 id / name / type：**

```python
def handler(nd, inp, cfg, nid):
    # 成功
    return {"msg": "执行成功", "status": 200, "result": {...}}
    # 参数错误
    return {"msg": "缺少必填配置", "status": 400, "result": {}}
    # 执行失败
    return {"msg": "异常信息", "status": 500, "result": {}}
```

**引擎 wrapper**：
```python
rawOutput = handler(nd, inp, cfg, nid)
output = {
    "id": nid,            # 引擎补
    "name": nodeLabel,     # 引擎补
    "type": nodeType,      # 引擎补
    "msg": rawOutput["msg"],
    "status": rawOutput["status"],
    "result": rawOutput["result"],
    "_upstream": [upstream_ids],
}
```

### 1.3 节点间数据传递契约

```
上游节点 output（6 key 全量）→ ctx 存储 → 下游节点 input
                                           │
                ┌──────────────────────────┘
                │ 只取上游 output.result，多上游按 key 合并
                ▼
          inputData = merge(所有上游.result)
          handler(inputData) → 返回 {msg, status, result} → 引擎包装 → 新 output
```

**强制规则**：

1. **ctx 存全量** — 上游 output（6 key 全量）存 `ctx[nodeId]`，写入日志完整可查
2. **input 只取 result** — 构造下游 input 时「只合并上游 `output.result` 的 key」，不读 `id`/`name`/`type`/`msg`/`status`
3. **handler 只管业务** — 只返回 `{msg, status, result}`，引擎补通用 key
4. **全链路 JSON** — 禁止字符串拼接**

`result` 里的业务 key 各节点自行定义，框架不规定、不管、不拦截。

---

## 二、状态码定义

| status | 含义 | 设置时机 |
|:--:|------|------|
| `200` | 成功 | handler 正常执行完成 |
| `400` | 参数错误 | 缺少必填配置项（如 source 未选数据源） |
| `404` | 资源不存在 | 数据源/工具/模型未找到 |
| `500` | 执行失败 | handler 内部异常（带 traceback） |
| `502` | 上游数据缺失 | 入边有连线但上游无 output |
| `503` | 超时 | 执行超过 `timeout_ms` |
| `504` | 外部服务不可用 | LLM/数据库/HTTP 数据源连接失败 |

---

## 三、12 种节点 — 完整 JSON 规范

### 3.0 开始 (start)

**流程起点**。

**output**：
```json
{
  "id": "n-1-xxx",
  "name": "开始",
  "type": "start",
  "msg": "流程已启动",
  "status": 200,
  "result": {
    "trigger_at": "2026-07-26 10:00:00",
    "params": {}
  }
}
```

---

### 3.1 数据源 (source)

**连接数据源，执行查询，返回数据**。

**配置**：
```json
{"datasource_id": "1", "table_name": "vessels", "query": "SELECT ...", "limit": 500}
```

**output**：
```json
{
  "id": "n-2-xxx",
  "name": "数据源",
  "type": "source",
  "msg": "查询成功，返回 5 条数据",
  "status": 200,
  "result": {
    "data": [{"name": "容器A", "OP_TEMP_MAX": "80"}, ...],
    "count": 5,
    "source": "1",
    "table": "vessels"
  }
}
```

**错误示例**：
```json
{"id":"n-2-xxx","name":"数据源","type":"source","msg":"未配置数据源 ID","status":400,"result":{}}
{"id":"n-2-xxx","name":"数据源","type":"source","msg":"数据源 1 不存在","status":404,"result":{}}
{"id":"n-2-xxx","name":"数据源","type":"source","msg":"MySQL 连接失败: refused","status":504,"result":{}}
```

---

### 3.2 过滤 (filter)

**DSL 表达式过滤上游数据**。

**配置**：
```json
{"condition": "$.attr(\"OP_TEMP_MAX\") > 60"}
```

**output**：
```json
{
  "id": "n-3-xxx",
  "name": "过滤",
  "type": "filter",
  "msg": "5 条中匹配 3 条",
  "status": 200,
  "result": {
    "filtered_data": [{"name": "容器A", "OP_TEMP_MAX": "80"}, ...],
    "total": 5,
    "matched": 3,
    "condition": "$.attr(\"OP_TEMP_MAX\") > 60"
  }
}
```

---

### 3.3 转换/映射 (transform)

**字段名映射：旧字段名 → 新字段名**。

**配置**：
```json
{"mapping": {"OP_TEMP_MAX": "操作温度上限", "MEDIA_NAME": "介质名称"}}
```

**output**：
```json
{
  "id": "n-4-xxx",
  "name": "转换",
  "type": "transform",
  "msg": "字段映射完成，处理 3 条",
  "status": 200,
  "result": {
    "transformed_data": [{"操作温度上限": "80", "介质名称": "氯"}, ...],
    "mapped": 3,
    "mapping": {"OP_TEMP_MAX": "操作温度上限"}
  }
}
```

---

### 3.4 合并/Join (join)

**多上游数据合并成一路**。

**output**：
```json
{
  "id": "n-5-xxx",
  "name": "合并",
  "type": "join",
  "msg": "合并完成，2 路上游共 8 条",
  "status": 200,
  "result": {
    "merged_data": [{...}, {...}, ...],
    "source_count": 2,
    "total_records": 8
  }
}
```

---

### 3.5 聚合 (aggregate)

**count/sum/avg/max/min 统计**。

**配置**：
```json
{"field": "操作温度上限", "metric": "avg", "group_by": "介质名称"}
```

**output**：
```json
{
  "id": "n-6-xxx",
  "name": "聚合",
  "type": "aggregate",
  "msg": "聚合完成，2 个分组",
  "status": 200,
  "result": {
    "aggregated": [
      {"group": "氯", "count": 1, "avg": 80.0},
      {"group": "水", "count": 1, "avg": 45.0}
    ]
  }
}
```

---

### 3.6 输出 (sink)

**数据写入 Memgraph 图数据库**。

**配置**：
```json
{"ont_type": "M_ENTITY", "mode": "merge", "field_mapping": {"操作温度上限": "OP_TEMP_MAX"}}
```

**output**：
```json
{
  "id": "n-7-xxx",
  "name": "输出",
  "type": "sink",
  "msg": "写入 Memgraph 成功，3 条",
  "status": 200,
  "result": {
    "imported": 3,
    "total": 3,
    "ont_type": "M_ENTITY"
  }
}
```

---

### 3.7 LLM 智能体 (agent)

**LLM 分析上游数据**。

**配置**：
```json
{"system_prompt": "你是数据分析助手", "temperature": 0, "output_field": "response"}
```

**output**：
```json
{
  "id": "n-8-xxx",
  "name": "LLM 智能体",
  "type": "agent",
  "msg": "LLM 分析完成",
  "status": 200,
  "result": {
    "response": "容器A温度超标，存在氯离子应力腐蚀风险...",
    "model": "default",
    "data_size": 512
  }
}
```

**错误示例**：
```json
{"id":"n-8-xxx","name":"LLM 智能体","type":"agent","msg":"LLM 调用失败: timeout","status":504,"result":{}}
```

---

### 3.8 工具调用 (tool)

**调外部工具函数**。

**配置**：
```json
{"tool_name": "search_knowledge_graph", "tool_args": {"keyword": "容器"}}
```

**output**：
```json
{
  "id": "n-9-xxx",
  "name": "工具调用",
  "type": "tool",
  "msg": "搜索知识图谱完成，找到 3 个节点",
  "status": 200,
  "result": {
    "data": [{"id": 645, "name": "容器数据表", "props": {...}}, ...],
    "count": 3,
    "tool": "search_knowledge_graph"
  }
}
```

---

### 3.9 条件路由 (router)

**按条件决定走哪个下游分支**。

**配置**：
```json
{"condition": "$.attr(\"OP_TEMP_MAX\") > 60"}
```
或
```json
{"conditions": [{"key":"OP_TEMP_MAX","op":">","value":60,"route_to":"高温通道"}]}
```

**output**：
```json
{
  "id": "n-10-xxx",
  "name": "条件路由",
  "type": "router",
  "msg": "路由到「高温通道」",
  "status": 200,
  "result": {
    "route_to": "高温通道",
    "condition": "$.attr(\"OP_TEMP_MAX\") > 60",
    "matched": true
  }
}
```

---

### 3.10 人工审批 (approve)

**暂停流程，等待人工审批**。

**配置**：
```json
{"approve_type": "manager_approve"}
```

**output**：
```json
{
  "id": "n-11-xxx",
  "name": "人工审批",
  "type": "approve",
  "msg": "暂停等待人工审批",
  "status": 200,
  "result": {
    "approved": false,
    "pending": true,
    "approve_type": "manager_approve",
    "context": { ... }
  }
}
```

---

### 3.11 结束 (end)

**汇总全链路，标记完成**。

**output**：
```json
{
  "id": "n-12-xxx",
  "name": "结束",
  "type": "end",
  "msg": "流程结束，共 5 个节点",
  "status": 200,
  "result": {
    "done": true,
    "upstream_count": 5,
    "summary": { ... },
    "finished_at": "2026-07-26 10:00:05"
  }
}
```

---

## 四、完整管道示例

```
start → source(查MySQL) → filter(温度>60) → agent(LLM分析) → sink(写Memgraph) → end

start     output:  {id:"n-1",name:"开始",   type:"start",  msg:"流程已启动",       status:200,result:{trigger_at:"...",params:{}}}
source    output:  {id:"n-2",name:"数据源", type:"source", msg:"查询成功，5条",     status:200,result:{data:[...],count:5,source:"1"}}
filter    input ← 上游 result:{data:[...]}
          output:  {id:"n-3",name:"过滤",   type:"filter", msg:"5条中匹配3条",     status:200,result:{filtered_data:[...],matched:3,total:5}}
agent     input ← 上游 result:{filtered_data:[...]}
          output:  {id:"n-4",name:"LLM智能体",type:"agent", msg:"LLM分析完成",     status:200,result:{response:"容器A温度超标..."}}
sink      input ← 上游 result:{response:"..."}
          output:  {id:"n-5",name:"输出",   type:"sink",   msg:"写入Memgraph,3条", status:200,result:{imported:3,ont_type:"M_ENTITY"}}
end       output:  {id:"n-6",name:"结束",   type:"end",    msg:"流程结束,5节点",   status:200,result:{done:true,upstream_count:5}}
```

---

## 五、执行引擎

### 5.1 执行流程

```
1. 校验开始节点（0个→400 / >1个→400）
2. 从唯一 start BFS → 标记可达节点（孤岛跳过）
3. 拓扑排序 → 执行顺序
4. 逐节点执行：
   ├─ 收集上游 output.result → 合并为 input
   ├─ handler 返回 {id,name,type,msg,status,result}
   ├─ 写入 ontol_task_node_execution
   └─ ctx[nodeId] = output
5. 收尾 → execution.status=1(全部200)/2(有非200)
```

### 5.2 数据传递契约

```python
# handler 统一返回
def handler(...):
    return {"id": nid, "name": name, "type": tp, "msg": "...", "status": 200, "result": {...}}

# 下游取上游：只读 result
for upNid in upstreamNids:
    if upNid in ctx:
        inputData.update(ctx[upNid]["result"])
```

---

## 六、数据模型（10 张表，DB_SCHEMA §44-53）

| 编号 | 表 | 说明 |
|:---:|------|------|
| 44 | `ontol_task` | 任务主表 |
| 45 | `ontol_scheduled_jobs` | 定时调度 |
| 46 | `ontol_task_flow` | 画布流程 |
| 47 | `ontol_task_nodes` | 画布节点 |
| 48 | `ontol_task_edges` | 画布连线 |
| 49 | `ontol_task_execution` | 执行实例 |
| 50 | `ontol_task_node_execution` | 节点执行记录（input/output JSON） |
| 51 | `ontol_task_node_type` | 节点类型定义 |
| 52 | `ontol_task_node_config` | 节点运行时配置 |

---

## 七、API 端点

| 方法 | URL | 说明 |
|------|-----|------|
| GET | `/task-flows/{id}` | 加载画布 |
| POST | `/task-flows/{id}` | 保存画布 |
| POST | `/task-flows/{id}/run` | 执行管道 |
| GET | `/task-flows/{id}/executions` | 执行历史 |
| GET | `/task-flows/{id}/executions/{eid}` | 执行详情 |
| GET/POST/DELETE | `/task-node-config/{id}` | 节点配置 CRUD |
| GET | `/task-node-types` | 节点类型列表 |

---

## 八、前端工具栏

| 按钮 | 功能 |
|------|------|
| 💾 保存 | 全量保存画布 |
| ▶ 运行 | 保存→执行→显示结果面板 |
| 📊 日志 | 历史执行→点看详情 |
| ⊞ 适应 | 缩放 |
| 🗑 清空 | 清空画布 |
