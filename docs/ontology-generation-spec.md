# 生成本体规范

> **版本**: v2.0
> **生效日期**: 2026-07-21
> **适用范围**: LLM 文本提取 / 全自动导入 / 人工建模 / 推理机执行
> **关联规范**: [[docs/ontology-cascade-chain.md]] [[docs/edge-validation-modeling.md]] [[docs/edge-relation-types.md]]

---

## 1. 总则

### 1.1 核心原则

**有什么抽什么，没有跳过，不编造。**

业务规范的每一句话对照级联链逐环节检查：原文提到的就建节点写逻辑，没提到的就跳过。严禁凭空编造原文中不存在的概念。

### 1.2 一条规范 = 一个 M_ENTITY 的一套链

每条业务规范（如 BL-01）为一个核心实体建一套独立的级联链。若一个规范涉及多个独立实体，拆成多条链。

---

## 2. 生成流程

### 2.1 输入

一条业务规范文本，格式：

```
[规则编号] [规则名称] [涉及字段] [规则描述] [严重级别]
```

示例：`BL-01 氯离子应力腐蚀校验 MEDIA_NAME + OP_TEMP_MAX → MATERIAL_SHELL / MATERIAL_INTERNAL 若介质名称包含"氯"关键词且温度>60℃，则禁止选用S30408/S31603 ERROR`

### 2.2 步骤

| 步骤 | 做什么 | 依据 |
|:--:|------|------|
| 1 | 确定核心实体 | 原文中"对什么东西做校验/操作"的那个名词 |
| 2 | 沿级联链逐环节提取 | 场景→主体→质量→规则→行为→异常，有就抽，没有跳过 |
| 3 | 质量约束存 properties | 阈值、关键词、禁止/允许列表写进 M_QUALITY |
| 4 | 规则写 precondition 到边 | 边上的 if 条件 = 原文中的"若…则…"判定逻辑 |
| 5 | 行为写 func | 执行动作 = 原文中的"应选用/改为/替换为"操作 |
| 6 | 异常挂 R_RAISES 旁路 | 原文提及的违规/错误情况 |
| 7 | 标 action | new=新增 / modified=修改已有走审批 |

### 2.3 级联链逐环节检查清单

```
□ M_ENTITY   — 核心对象是什么？原文提到了吗？
□ M_SCENE    — 原文提到了场景/环境/上下文吗？没提就跳过
□ M_ACTOR    — 原文提到了谁操作/谁执行吗？没提就跳过
□ M_QUALITY  — 有阈值/关键词/禁止列表/约束值吗？有就建
□ M_RULE     — 有判定逻辑/校验条件吗？有就建
□ M_BEHAVIOR — 有执行动作/纠正操作吗？有就建，可以有多个
□ M_EXCEPTION— 原文提到了异常/违规/错误吗？有就挂 R_RAISES
```

---

## 3. 边校验规则

### 3.1 边 = if 条件

**precondition 写在边上**，表示"从 A 走到 B 必须满足什么"。

```
边.precondition = 等价的 if 代码条件
边.func         = 通过后执行什么
边.validationType = Strong（阻断） / Weak（提醒）
```


### 3.3 DSL 写法模板

| 原文表达 | DSL |
|----------|-----|
| 数值比较 | `$.attr(OP_TEMP_MAX) > 60` |
| 字符串包含 | `[MEDIA_NAME*=氯]` |
| AND 且 | `[MEDIA_NAME*=氯][OP_TEMP_MAX>60]` |
| 不等于 | `$.attr(MATERIAL) != S30408` |
| 等于 | `$.attr(MATERIAL) = S30408` |
| 属性存在 | `hasProperty:MEDIA_NAME` |
| 引用上游结果 | `$n([ruleId=BL-01]).attr(execution_val) = true` |

---

## 4. 通用生成模板

### 4.1 节点模板

```json
{
  "entities": [
    {"name": "<核心实体>", "ont_type": "M_ENTITY", "action": "new|modified",
     "properties": {"<涉及字段>": "<值或留空>", ...}},
    {"name": "<质量约束>", "ont_type": "M_QUALITY", "action": "new|modified",
     "properties": {"<阈值/关键词/禁止列表>": "<原文中的值>"}},
    {"name": "<规则校验>", "ont_type": "M_RULE", "action": "new|modified",
     "properties": {"ruleId": "<规则编号>"}},
    {"name": "<行为1>", "ont_type": "M_BEHAVIOR", "action": "new|modified",
     "properties": {"execution": "<DSL执行表达式>"}},
    {"name": "<行为2>", "ont_type": "M_BEHAVIOR", ...},
    {"name": "<异常>", "ont_type": "M_EXCEPTION", "action": "new|modified",
     "properties": {"严重级别": "<ERROR/WARNING>"}}
  ]
}
```

### 4.2 边模板

```
M_ENTITY ──R_VERIFIED_BY──→ M_QUALITY
  边属性: description="原文中的校验说明"

M_QUALITY ──R_GOVERNS──→ M_RULE
  边属性: precondition="<DSL if条件>"
          validationType="Strong|Weak"
          ruleId="<规则编号>"

M_RULE ──R_TRIGGERS──→ M_BEHAVIOR
  边属性: precondition="$n([ruleId=xxx]).attr(execution_val) = true"
          validationType="Strong|Weak"

M_QUALITY ──R_RAISES──→ M_EXCEPTION
  边属性: description="原文中的违规说明" (可选)
```

### 4.3 最低节点数

```
最少: 1 M_ENTITY（仅一个实体，无校验逻辑）
常见: M_ENTITY + M_QUALITY + M_RULE + 1~N M_BEHAVIOR
完整: M_ENTITY + M_SCENE + M_ACTOR + M_QUALITY + M_RULE + 1~N M_BEHAVIOR + M_EXCEPTION
```

---

## 5. 示例

### 5.1 完整链路（原文什么都提到了）

> 在双11促销场景下，风控系统对订单金额进行校验：若单笔订单>5000元且收货地址为高风险地区，则触发人工审核，否则自动放行。

```
订单(M_ENTITY)
  ──R_CONTAINS──→ 双11促销场景(M_SCENE)
                      ──R_CONTAINS──→ 风控系统(M_ACTOR)
                                          ──R_VERIFIED_BY──→ 订单金额校验要求(M_QUALITY)
                                            properties: { 金额阈值: 5000, 高风险地区: [...] }
                                          ──R_GOVERNS──→ 金额校验规则(M_RULE)
                                            边: precondition: $n([amount>5000][address*=高风险]).attr(*)
                                                validationType: Strong
                                          ──R_TRIGGERS──→ 人工审核(M_BEHAVIOR)
                                            边: precondition: $n([ruleId=xxx]).attr(execution_val)=true
                                                func: $.attr(status, 待审核)
```

### 5.2 最短链路（只有实体+规则+行为，原文没提场景和主体）

> 若介质含氯且温度>60℃，则筒体材质禁止选用S30408。

```
容器(M_ENTITY)
  ──R_VERIFIED_BY──→ 抗氯离子应力腐蚀要求(M_QUALITY)
     properties: { 介质关键词:"氯", 温度阈值:"60℃", 禁止材质:"S30408" }
  ──R_GOVERNS──→ BL-01校验(M_RULE)
     precondition: $n([MEDIA_NAME*=氯][OP_TEMP_MAX>60]).attr(*)
     validationType: Strong
  ──R_TRIGGERS──→ 筒体选材(M_BEHAVIOR)
     precondition: $n([ruleId=BL-01]).attr(execution_val)=true
     func: $.attr(MATERIAL_SHELL, 双相钢)
```

M_SCENE 和 M_ACTOR 原文没提，不编。

---

## 6. 领域模型生成基线与副本隔离

本节仅约束 `/domain-model` 的“生成本体”能力；它把领域模板编译为可供浏览和场景配置读取的**原始图基线**，不等同于本章从文本生成的推理链。

1. 原始领域实体以 `source_id = ontol_domain_model.id` 标识，只有 `M_ENTITY` 才可进入场景实体选择。
2. 原始特征本体以 `source_id = ontol_feature_model.id` 标识，可挂接到实体，但不作为场景实体或推理入口。
3. 同名不是唯一条件。生成节点和关系必须按资产 `source_id` 定位，确保不同模板的同名实体可同时存在；`template_id` 仅保留兼容映射。
4. 生成过程只增量同步原始图：已存在的资产节点/边更新，尚未生成的资产节点/边创建。原始节点不由本流程删除。
5. 原始资产 `version` 在资产或字段保存时由服务端按当前值原子递增，并写入对应图节点；创建资产固定从 `1` 开始。客户端、导入数据和 upsert 不得指定 `version`。
6. 实体父级、特征父级、特征所属实体或关系类型发生变化时，生成过程必须按稳定的原始边 `source_id` 更新、重建或删除失效的**原始边**，不得残留解除前的关系。
7. 已有推理副本（`copy_version` 非空）必须完全保持不变。副本的 `source_id` 存原始图元素的正整数 `snowflake_id`，原始节点的 `source_id` 存本体资产 UUID；模板生成、场景选择或原始图编辑流程不得匹配副本。
8. 生成器必须使用无上限或分页遍历获取全部有效资产和字段；不得复用前端列表的分页默认值。未加载的有效资产不得被当作失效资产清理其原始生成边。
9. 历史节点或边缺少资产 UUID `source_id` 时，生成器不得按名称或 `template_id` 自动接管。必须通过可审计的受控迁移确认其来源并回填溯源键；无法确认的节点保留为人工图数据。
10. 生成过程所需的锁和幂等辅助元数据不属于本体资产图。它们不得出现在公共图节点、Schema、统计或质量扫描结果中，也不得缺少业务 `snowflake_id` 后被公共图读取假定为业务节点。

---

> **维护者**: 开发团队
> **关联规范**: [[docs/ontology-cascade-chain.md]] [[docs/edge-validation-modeling.md]] [[docs/edge-relation-types.md]]
