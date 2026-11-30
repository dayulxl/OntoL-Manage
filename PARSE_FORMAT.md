# AI三元组 解析格式

> **API**: `POST /upload/parse`  
> **版本**: v1.0 | **生效日期**: 2026-07-31  

---

## 请求

```json
{"filename": "文件名.docx", "model": "LLM配置ID"}
```

## 响应示例

```json
{
  "filename": "容器数据表.docx",
  "entity_count": 6,
  "conflict_entity_count": 0,
  "relationship_count": 8,
  "type_counts": {"M_ENTITY": 1, "M_QUALITY": 1, "M_RULE": 1, "M_BEHAVIOR": 2, "M_EXCEPTION": 1},
  "entities": [
    {
      "name": "容器数据表",
      "ont_type": "M_ENTITY",
      "domain_type": "压力容器",
      "domain_code": "GB/T_150-2024",
      "action": "new",
      "_graph_status": "new",
      "properties": {
        "code": "VESSEL_001",
        "description": "工艺专业的容器数据表，用于记录筒体和内件材质选型",
        "verification_state": "0",
        "source_type": "0"
      }
    },
    {
      "name": "抗氯离子应力腐蚀要求",
      "ont_type": "M_QUALITY",
      "domain_type": "",
      "domain_code": "",
      "action": "new",
      "_graph_status": "new",
      "properties": {
        "description": "容器筒体和内件材质需抗氯离子应力腐蚀",
        "MEDIA_NAME": "氯,Cl⁻,盐水,海水",
        "OP_TEMP_MAX": "60",
        "MATERIAL_SHELL": "S30408,S31603",
        "严重级别": "ERROR"
      }
    },
    {
      "name": "氯离子应力腐蚀校验",
      "ont_type": "M_RULE",
      "domain_type": "",
      "domain_code": "",
      "action": "new",
      "_graph_status": "new",
      "properties": {
        "ruleId": "BL-01",
        "precondition": "$.attr(\"MATERIAL_SHELL\").not_().contains(\"S30408,S31603\")",
        "description": "校验容器筒体和内件材质是否满足抗氯离子应力腐蚀要求"
      }
    },
    {
      "name": "筒体选材",
      "ont_type": "M_BEHAVIOR",
      "domain_type": "",
      "domain_code": "",
      "action": "new",
      "_graph_status": "new",
      "properties": {
        "precondition": "$.attr(\"execution_val\") = true",
        "execution": "$.attr(\"MATERIAL_SHELL\", \"双相钢\")",
        "cost": "[{\"name\":\"双相钢板材\",\"type\":\"M_ENTITY\",\"amount\":500,\"unit\":\"kg\"}]",
        "description": "若校验不通过，筒体材质选用双相钢或镍基合金"
      }
    },
    {
      "name": "内件选材",
      "ont_type": "M_BEHAVIOR",
      "domain_type": "",
      "domain_code": "",
      "action": "new",
      "_graph_status": "new",
      "properties": {
        "precondition": "$.attr(\"execution_val\") = true",
        "execution": "$.attr(\"MATERIAL_INTERNAL\", \"镍基合金\")",
        "cost": "[{\"name\":\"镍基合金板材\",\"type\":\"M_ENTITY\",\"amount\":200,\"unit\":\"kg\"}]",
        "description": "内件材质选用镍基合金"
      }
    },
    {
      "name": "材质违规告警",
      "ont_type": "M_EXCEPTION",
      "domain_type": "",
      "domain_code": "",
      "action": "new",
      "_graph_status": "new",
      "properties": {
        "description": "筒体或内件材质不满足抗氯离子应力腐蚀要求时触发告警",
        "严重级别": "ERROR"
      }
    }
  ],
  "relationships": [
    {
      "type": "R_VERIFIED_BY",
      "start_node_id": "容器数据表",
      "end_node_id": "抗氯离子应力腐蚀要求",
      "action": "new",
      "properties": {
        "description": "容器选材需通过抗氯离子应力腐蚀校验"
      }
    },
    {
      "type": "R_GOVERNS",
      "start_node_id": "抗氯离子应力腐蚀要求",
      "end_node_id": "氯离子应力腐蚀校验",
      "action": "new",
      "properties": {
        "precondition": "$.attr(\"MEDIA_NAME\").contains(\"氯,Cl⁻,盐水,海水\") AND $.attr(\"OP_TEMP_MAX\") > 60",
        "validationType": "Strong",
        "ruleId": "BL-01",
        "description": "if (介质含氯 AND 温度>60) → 进入规则校验"
      }
    },
    {
      "type": "R_TRIGGERS",
      "start_node_id": "氯离子应力腐蚀校验",
      "end_node_id": "筒体选材",
      "action": "new",
      "properties": {
        "precondition": "$.attr(\"execution_val\") = true",
        "description": "if (规则通过) → 执行筒体选材"
      }
    },
    {
      "type": "R_TRIGGERS",
      "start_node_id": "氯离子应力腐蚀校验",
      "end_node_id": "内件选材",
      "action": "new",
      "properties": {
        "precondition": "$.attr(\"execution_val\") = true",
        "description": "if (规则通过) → 执行内件选材"
      }
    },
    {
      "type": "R_PRODUCES",
      "start_node_id": "筒体选材",
      "end_node_id": "容器数据表",
      "action": "new",
      "properties": {
        "description": "筒体选材结果写入容器数据表"
      }
    },
    {
      "type": "R_PRODUCES",
      "start_node_id": "内件选材",
      "end_node_id": "容器数据表",
      "action": "new",
      "properties": {
        "description": "内件选材结果写入容器数据表"
      }
    },
    {
      "type": "R_RAISES",
      "start_node_id": "氯离子应力腐蚀校验",
      "end_node_id": "材质违规告警",
      "action": "new",
      "properties": {
        "description": "校验不通过时抛出材质违规告警"
      }
    },
    {
      "type": "R_RAISES",
      "start_node_id": "抗氯离子应力腐蚀要求",
      "end_node_id": "材质违规告警",
      "action": "new",
      "properties": {
        "description": "材质选型直接违规时抛出告警"
      }
    }
  ],
  "conflict_entities": [],
  "classification_log": [
    {"entity": "容器数据表", "ont_type": "M_ENTITY", "reason": "识别为核心业务对象 '容器数据表'，ont_type=M_ENTITY"},
    {"entity": "抗氯离子应力腐蚀要求", "ont_type": "M_QUALITY", "reason": "包含质量阈值关键词: '氯'、'>60℃'、'禁止选用'"},
    {"entity": "氯离子应力腐蚀校验", "ont_type": "M_RULE", "reason": "识别到规则校验逻辑: '若…则…'条件句，ruleId=BL-01"},
    {"entity": "筒体选材", "ont_type": "M_BEHAVIOR", "reason": "识别到执行动作: '应选用双相钢或镍基合金'"},
    {"entity": "内件选材", "ont_type": "M_BEHAVIOR", "reason": "识别到执行动作: 内件材质选型"},
    {"entity": "材质违规告警", "ont_type": "M_EXCEPTION", "reason": "识别到严重级别 ERROR 的异常告警"}
  ],
  "filled_count": 15,
  "fill_log": [
    "实体 '容器数据表' (M_ENTITY) 填写了 4 个属性: code, description, verification_state, source_type",
    "实体 '抗氯离子应力腐蚀要求' (M_QUALITY) 填写了 5 个属性: description, MEDIA_NAME, OP_TEMP_MAX, MATERIAL_SHELL, 严重级别",
    "实体 '氯离子应力腐蚀校验' (M_RULE) 填写了 2 个属性: precondition, description",
    "实体 '筒体选材' (M_BEHAVIOR) 填写了 3 个属性: precondition, cost, description",
    "实体 '内件选材' (M_BEHAVIOR) 填写了 3 个属性: precondition, cost, description",
    "实体 '材质违规告警' (M_EXCEPTION) 填写了 1 个属性: description"
  ],
  "fill_summary": "共填写 15 个属性字段",
  "chunks_total": 1,
  "chunks_success": 1,
  "chunks_failed": 0,
  "log_id": "abc123def456"
}
```

---

## 字段说明

### 顶层

| 字段 | 类型 | 说明 |
|------|:--:|------|
| `filename` | string | 来源文件名 |
| `log_id` | string | 上传监管日志 ID，用于追踪导入进度 |
| `entity_count` | int | 解析出的实体总数 |
| `conflict_entity_count` | int | ont_type 冲突的实体数（已写入审核表） |
| `relationship_count` | int | 解析出的关系总数 |
| `filled_count` | int | 属性填写总数 |
| `chunks_total` | int | 文件分块总数 |
| `chunks_success` | int | 成功解析的分块数 |
| `chunks_failed` | int | 解析失败的分块数 |
| `type_counts` | dict | 各 ont_type 的实体数量统计 |
| `fill_summary` | string | 属性填写摘要 |

### entities — 实体列表

| 字段 | 类型 | 说明 |
|------|:--:|------|
| `name` | string | 实体名称 |
| `ont_type` | string | 本体类型（M_ENTITY / M_BEHAVIOR / M_RULE / M_QUALITY / M_SCENE / M_ACTOR / M_EXCEPTION / M_TEMPLATE / M_EVENT） |
| `domain_type` | string | 业务分类名，不能跟 ont_type 一样 |
| `domain_code` | string | 业务编码，优先国标 |
| `action` | string | `"new"`（新增，直接入库）/ `"modified"`（修改已有，走审核） |
| `_graph_status` | string | 图查重结果：`"new"` / `"existing"` / `"conflict"` |
| `properties` | dict | 实体属性键值对 |

#### properties 关键字段

| 属性 | 适用类型 | 说明 |
|------|----------|------|
| `description` | 所有 | 实体说明描述 |
| `precondition` | M_BEHAVIOR / M_RULE | DSL 前置校验表达式，一行 |
| `precondition_val` | 所有 | DSL 校验结果（推理机写入） |
| `precondition_msg` | 所有 | 校验返回信息（推理机写入） |
| `execution` | M_BEHAVIOR | DSL 执行动作，一行 |
| `execution_val` | 所有 | 执行结果（推理机写入） |
| `execution_msg` | 所有 | 执行返回信息（推理机写入） |
| `cost` | M_BEHAVIOR | 资源消耗 JSON 数组 |
| `ruleId` | M_RULE | 规则编号（如 BL-01） |

#### _graph_status 三种状态

| 值 | 含义 | 行为 |
|------|------|------|
| `"new"` | 图中不存在 | 直接入库 |
| `"existing"` | 图中已存在且 ont_type 一致 | 标记 `action="modified"`，走审核 |
| `"conflict"` | 图中已存在但 ont_type 不一致 | 写入审核表 `ontol_audit_log`，不导入 |

### relationships — 关系列表

| 字段 | 类型 | 说明 |
|------|:--:|------|
| `type` | string | 关系类型，10 种 R_* 裸值（R_CONTAINS / R_TRIGGERS / R_GOVERNS / R_RAISES / R_INSTANTIATES / R_SUBCLASS_OF / R_SUPERCLASS_OF / R_CALLS / R_DEPENDS_ON / R_GENERATES / R_PRODUCES / R_VERIFIED_BY） |
| `start_node_id` | string | 起始实体 name |
| `end_node_id` | string | 目标实体 name |
| `action` | string | `"new"` / `"modified"` |
| `properties` | dict | 边属性（precondition / execution / validationType / ruleId / description 等） |

#### properties 关键字段

| 属性 | 说明 |
|------|------|
| `precondition` | 边前置校验 DSL，一行 |
| `execution` | 边执行动作 DSL |
| `validationType` | `"Strong"`（阻断）/ `"Weak"`（提醒） |
| `ruleId` | 规则本体 ID |
| `description` | 边的作用说明 |

### conflict_entities — 冲突实体

| 字段 | 说明 |
|------|------|
| `name` | 冲突实体名称 |
| `ont_type` | LLM 识别的本体类型 |
| `_graph_status` | `"conflict"` |
| `_existing_node_id` | 图中已有节点的 snowflake_id |
| `_existing_props` | 图中已有节点的属性 |
| `_conflict_reason` | 冲突原因描述 |

### classification_log — 分类日志

```json
[
  {"entity": "实体名", "ont_type": "M_ENTITY", "reason": "分类依据"},
  ...
]
```

### fill_log — 属性填写日志

```json
[
  "实体 '实体名' (M_ENTITY) 填写了 N 个属性: field1, field2, ...",
  ...
]
```

---

## 处理流程

```
Step 1 (classify_ontology_elements)
  ├─ 1a LLM: 实体识别与分类 → entities[]
  ├─ 1b LLM: 关系提取 → relationships[]
  └─ 代码: 实体按 name 去重 + 关系按 (start_node_id, type, end_node_id) 三元组去重 + 图查重标注 _graph_status

Step 3 (fill_entity_values)
  └─ LLM: 按 ont_type 注入字段模板 → 填写属性值 → 返回 filled_count + fill_log + fill_summary
```

---

## 导入图数据库

解析完成后调用 `POST /upload/import-entities`：

```json
{
  "filename": "容器数据表.docx",
  "entities": [...],
  "relationships": [...],
  "scene_ids": ["场景ID"],
  "log_id": "abc123def456"
}
```

| action | _graph_status | 行为 |
|:------:|------|------|
| `"new"` | `"new"` | 分配 snowflake_id → 写入 Memgraph 图节点/边 |
| `"modified"` | `"existing"` | 写入审核表 `ontol_audit_log`，人工审批后入库 |
| 任意 | `"conflict"` | 已写入审核表，从正常导入管线跳过 |
