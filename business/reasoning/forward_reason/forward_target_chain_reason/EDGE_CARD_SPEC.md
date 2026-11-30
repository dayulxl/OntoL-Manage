# edge_card 响应规范

`edge_card` 是推理机 Step 3 (`chain_step2_reason`) 的唯一产出格式，SSE 事件 `event="edge_card"`。

## 完整格式

```json
{
  "source": {
    "snowflake_id": "870326771755651072",
    "name": "容器数据表",
    "description": "",
    "impact_oneself": "",
    "impacted_by": "",
    "precondition_msg": "",
    "execution_msg": "",
    "copy_state": "",
    "copy_version": "dda158d04ec64ac4"
  },
  "relation": {
    "snowflake_id": "869266768168882177",
    "name": "验证/差距分析",
    "rel_type": "R_VERIFIED_BY",
    "relation_name": "验证/差距分析",
    "description": "",
    "impacted_by": "",
    "condition_msg": "",
    "execution_msg": "",
    "copy_state": "02"
  },
  "target": {
    "snowflake_id": "870326771860508672",
    "name": "材质合规检查",
    "description": "校验容器数据表中筒体和内件材质是否满足选材规范",
    "impact_oneself": "自检→通过：材质合规",
    "impacted_by": "",
    "precondition_msg": "材质校验表达式求值为true",
    "execution_msg": "",
    "copy_state": "",
    "copy_version": "dda158d04ec64ac4"
  },
  "target_sf": 870326771860508672,
  "status": "02",
  "blocked_by": ""
}
```

## 字段定义

### source / target（节点）

节点数据由 `_node_card()` 从副本节点属性提取，key 列表定义在 `step3_reason.py:225`：

| 字段 | 类型 | 来源属性 | 说明 |
|------|:--:|------|------|
| `snowflake_id` | string | `snowflake_id` | 副本节点 snowflake_id |
| `name` | string | `name` 或 `code` | 节点名称 |
| `description` | string | `description` | 节点说明描述 |
| `impact_oneself` | string | `impact_oneself` | 自身行为：自检/执行结果 |
| `impacted_by` | string | `impacted_by` | 受到的外部影响 |
| `precondition_msg` | string | `precondition_msg` | DSL precondition 求值结果 |
| `execution_msg` | string | `execution_msg` | DSL execution 求值结果 |
| `copy_state` | string | `copy_state` | 推理状态，见状态编码 |
| `copy_version` | string | `copy_version` | 副本 ID |

### relation（边）

边数据由 `chain_step2_reason` 的 recurse 内联构造（`_edge_card` 已随 `_infer_edge` 删除）：

| 字段 | 类型 | 来源属性 | 说明 |
|------|:--:|------|------|
| `name` | string | `translate_edge_type(rel_type)` | 边中文名（阻断时为「阻断」） |
| `rel_type` | string | 边原生类型 | 如 `R_VERIFIED_BY`、`R_GOVERNS`（阻断时为空） |
| `copy_state` | string | `copy_state` | 推理状态（`02` 通过 / `04` 阻断） |

### 顶层

| 字段 | 类型 | 说明 |
|------|:--:|------|
| `status` | string | 整体状态：`"02"`=通过 / `"04"`=阻断 |
| `blocked_by` | string | 阻断原因，多原因以 `; ` 分隔 |
| `target_sf` | int | 目标副本节点 snowflake_id |

## 状态编码

定义于 `business/dynamic_constant/copy_data_status_const.py`：

| 编码 | 常量 | 含义 |
|:--:|------|------|
| `00` | `INFERENCE_STATE_DEFAULT` | 待推理 |
| `02` | `INFERENCE_STATE_DONE` / `STATUS_DONE` | 推理通过 |
| `04` | `INFERENCE_STATE_BLOCKED` / `STATUS_BLOCKED` | 阻断/停止 |

## 三种产出形态

推理机每一步产 1 张 card，共三种形态：

### 1. 正常通过 `status="02"`

源节点 precondition → db_dynamic_source → execution 全部通过时的完整三段式卡片：

```
源节点 ① precondition → ② db_dynamic_source → ③ execution 通过
```

### 2. 边阻断 `status="04"`

边 condition ③ 不成立 或 目标节点 precondition ⑤ 不通过时，card 仍正常三段式产出，但 `status="04"` + `blocked_by` 注明原因：

```json
{
  "source": {"name": "材质合规检查"},
  "relation": {"rel_type": "R_GOVERNS", "name": "约束/管辖", "copy_state": "02"},
  "target": {"name": "湿硫化氢腐蚀校验", "copy_state": "04"},
  "status": "04",
  "blocked_by": "目标节点阻断"
}
```

阻断同时触发 `_cascade_block`：阻断源 + 下游 `ds_node_cnt` 层（默认 5）节点及出边全部标 `04`。

### 3. 源节点 DSL 报错阻断 `status="04"`

源节点 ① precondition DSL 执行报错（语法错误）时，与 precondition 不通过同样走级联阻断，卡片退化为"关系=阻断"形态，产单卡后 `return`（级联下游阻断）：

```json
{
  "source": {"name": "材质合规检查", "copy_state": "04"},
  "relation": {"name": "阻断", "rel_type": "", "copy_state": "04"},
  "target": {"name": "—", "snowflake_id": "", "copy_state": ""},
  "status": "04",
  "blocked_by": "源节点「材质合规检查」DSL错误: …"
}
```

## 推理管线（recurse 裂变遍历）

推理机按 DFS 递归裂变遍历执行，定义在 `chain_step2_reason` 的 `recurse` 中：

```
链推理 — 每个节点（DFS 递归）
├── ① src precondition → DSL 求值
│   ├── DSL 报错 / false → _cascade_block → edge_card(04) → return
│   └── true → 写 precondition_val/msg + impact_oneself
├── ② db_dynamic_source 裂变 → 查询外部数据
│   ├── 返回 N 行 → multi 节点裂变 N 份副本
│   ├── 空数据 / SQL 报错 → 宽容不裂变，impact_oneself 说明「未裂变」
│   └── 无配置 → 不裂变
├── ③ src execution → DSL 执行（仅①通过时）
│   └── 写 execution_val/msg + impact_oneself
├── ④ 递归下游 → 沿原始出边建副本边 → 递归目标节点（重新走①~③）
│   └── 每跳产 edge_card — status = 04 if 阻断 else 02
└── 非 multi 节点去重（visited_non_multi），multi 节点不去重
```

## 前端渲染约定

- **边为中心**：每条 card 展示 `源 → 关系类型 → 目标` 三段
- **状态着色**：`02` 绿（通过）、`04` 红（阻断）
- **关键字段**：`precondition_msg`、`execution_msg`、`impacted_by`、`impact_oneself` 有值才显示
- **可见范围**：每跳产 1 张 card

## SSE 事件流

推理机 SSE 事件顺序：

```
event: step_start  data: {"step": 2, "message": "链推理开始 — 共 N 条边"}
event: edge_card   data: {card1}
event: edge_card   data: {card2}
...
event: log         data: {"message": "Step 2 完成 — 裂变图遍历推理 (N 条边)"}
event: done        data: {"copy_version": "...", "clone_count": N, "edge_count": N}
```
