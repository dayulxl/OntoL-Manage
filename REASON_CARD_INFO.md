# 推理边卡片格式规范

链路推理系统 `call_reasoner` → `filter_engine` → `chain_step2_reason` → SSE `edge_card` 事件。

每条 `edge_card` 是三段式结构：**源节点(source) → 边(relation) → 目标节点(target)**。

---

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
    "impact_oneself": "",
    "impacted_by": "",
    "precondition_msg": "",
    "execution_msg": "",
    "copy_state": "",
    "copy_version": "dda158d04ec64ac4"
  },
  "target_sf": 870326771860508672,
  "status": "02",
  "blocked_by": ""
}
```

---

## 字段说明

### source（源节点）

| 字段 | 说明 |
|------|------|
| `snowflake_id` | 副本节点 snowflake_id |
| `name` | 节点名称 |
| `description` | 节点说明描述 |
| `impact_oneself` | 自身行为：自检/执行结果 |
| `impacted_by` | 受到的外部影响 |
| `precondition_msg` | 前置校验结果（DSL 求值 → 通过/阻断） |
| `execution_msg` | 执行行为结果 |
| `copy_state` | 02=通过，04=阻断 |
| `copy_version` | 副本ID |

### relation（边）

| 字段 | 说明 |
|------|------|
| `snowflake_id` | 边 snowflake_id |
| `name` | 边中文名（来自 `translate_edge_type`） |
| `rel_type` | 边原始类型，如 `R_VERIFIED_BY` |
| `relation_name` | 同上 |
| `description` | 边说明 |
| `impacted_by` | 边受影响原因 |
| `condition_msg` | 边 condition 校验结果 |
| `execution_msg` | 边执行结果 |
| `copy_state` | 02=通过，04=阻断 |

### target（目标节点）

字段同 source。

### 顶层

| 字段 | 说明 |
|------|------|
| `status` | `"02"`=通过 / `"04"`=阻断（同 copy_data_status_const） |
| `blocked_by` | 阻断原因（多条分号分隔） |
| `target_sf` | 目标副本节点 snowflake_id |

---

## 输出示例

```json
[
  {
    "source": {"name": "容器数据表", "copy_state": "" },
    "relation": {"rel_type": "R_VERIFIED_BY", "name": "验证/差距分析", "copy_state": "02"},
    "target": {"name": "材质合规检查", "description": "校验容器数据表...", "copy_state": ""},
    "status": "02"
  },
  {
    "source": {"name": "材质合规检查", "copy_state": ""},
    "relation": {"rel_type": "R_GOVERNS", "name": "约束/管辖", "copy_state": "02"},
    "target": {"name": "湿硫化氢腐蚀校验", "precondition_msg": "容器数据表的MEDIA_NAME不含H2S → 未命中", "copy_state": "04"},
    "status": "04",
    "blocked_by": "目标节点阻断"
  },
  {
    "source": {"name": "材质合规检查", "copy_state": ""},
    "relation": {"rel_type": "R_GOVERNS", "name": "约束/管辖", "copy_state": "02"},
    "target": {"name": "是否提交表单", "impacted_by": "受到不锈钢热处理禁忌的阻断影响", "copy_state": "04"},
    "status": "04",
    "blocked_by": "目标节点阻断"
  }
]
```

---

## 前端渲染规则

- **边为中心**：每条 card 展示"源 → 关系类型 → 目标"三段
- **状态着色**：`"02"` 绿色（通过），`"04"` 红色（阻断）
- **关键字段**：`precondition_msg`、`execution_msg`、`impacted_by`、`impact_oneself` 有值才显示
- **可见范围**：每一跳（源 prep→exec → 边 condition→exec → 目标 prep→exec）产一张 card
