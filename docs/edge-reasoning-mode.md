# 边关系推理规范

> **版本**: v4.0
> **生效日期**: 2026-07-31
> **适用范围**: Memgraph 图数据库所有边的推理流程定义

---

## 1. 核心定义（2026-07-31）

**新流程**：
1. **大模型**根据初始节点 + 目标节点 → 调用 PathFinder 过滤出候选路径
2. **推理机**调用 DSL 翻译器拿结果 → 根据结果修改数据状态或跳过
3. **所有边类型统一参与**，不再按前缀区分路由

```
大模型路径筛选 → 推理机（调用 DSL 翻译器拿结果 → 根据结果修改数据状态或跳过）→ 产出 edge_card
     ↑                  ↑
 初始+目标节点      precondition/execution
```

> **历史**：v2.x 版本通过 `type(r) STARTS WITH 'RULEDRIVEN'` 按前缀路由边。v3.0（2026-07-27）取消前缀过滤但未明确分工。v4.0（2026-07-31）明确大模型管路径筛选、推理机调用 DSL 拿结果后修改数据状态或跳过。

---

## 2. 边类型

所有边统一使用裸 `R_*` 格式（10 种）。推理机不区分边类型，所有边均参与推理。

---

## 3. 边属性

| # | 属性 | 类型 | 职责 | 示例值 |
|---|------|------|------|--------|
| 1 | `precondition` | string | 前置条件 DSL | `"$.attr(\"MEDIA_NAME\").contains(\"氯,Cl⁻\")"` |
| 2 | `precondition_val` | string | 条件求值结果（推理机写入） | `true` / `false` |
| 3 | `precondition_msg` | string | 校验返回信息（推理机写入） | `"属性 介质名称 包含 氯 → 成立"` |
| 4 | `execution` | string | 执行动作 DSL | `"$.attr(status, 待审核)"` |
| 5 | `execution_val` | string | 执行返回值（推理机写入） | — |
| 6 | `execution_msg` | string | 执行返回信息（推理机写入） | `"已设置 status = 待审核"` |
| 7 | `validationType` | string | 校验级别 | `Strong`（阻断）/ `Weak`（提醒） |
| 8 | `ruleId` | string | 规则本体 ID | `"BL-01"` |
| 9 | `description` | string | 作用说明 | `"if (介质含氯 AND 温度>60) → 进入规则校验"` |
| 10 | `synonym` | string | 同义词 | `"派生自"` |
| 11 | `queryVariant` | string | 错意词/变体词 | `"继承于"` |

## 4. 推理引擎处理流程（2026-07-31）

```
① 大模型: 根据初始节点 + 目标节点 → PathFinder 过滤候选路径
         shortestPath / weightedPath / fullChainPath / minCostPath / maxValuePath

② 推理机: 调用 DSL 翻译器拿结果 → 根据结果修改状态或跳过
    对每条边:
      ├─ 源节点 precondition → 不通过则跳过该节点所有出边
      ├─ 源节点 execution
      ├─ 边 precondition → 不通过则跳过该边
      ├─ 边 execution
      ├─ 目标节点 precondition → 不通过则跳过该边
      └─ 目标节点 execution

③ 产出: edge_card {source, relation, target, status, blocked_by}
```

## 5. 示例

```json
// 所有边统一使用裸 R_* 格式，推理机调用 DSL 拿结果后修改状态或跳过
{"type": "R_GOVERNS", "properties": {
    "precondition": "$.attr(\"MEDIA_NAME\").contains(\"氯,Cl⁻\") AND $.attr(\"OP_TEMP_MAX\") > 60",
    "validationType": "Strong", "ruleId": "BL-01",
    "description": "if (介质含氯 AND 温度>60) → 进入规则校验"
}}

{"type": "R_VERIFIED_BY", "properties": {
    "precondition": "$.attr(\"material\") = \"316L\"",
    "validationType": "Weak",
    "description": "容器选材需通过抗氯离子应力腐蚀校验"
}}
```

---
