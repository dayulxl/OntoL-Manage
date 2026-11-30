"""本体级联顺序 — chat_agent / upload 管道 共享提示词片段。

使用方式:
    from business.prompts import ONTOLOGY_CASCADE_SPEC, ONTOLOGY_CASCADE_BRIEF

    # chat_agent / build_ontology_prompt — 完整版
    system_prompt += ONTOLOGY_CASCADE_SPEC

    # build_classify_prompt — 精简版
    classify_prompt += ONTOLOGY_CASCADE_BRIEF
"""

ONTOLOGY_CASCADE_SPEC = """# 本体级联顺序（核心框架）

所有业务闭环遵循以下级联链。分析任何业务问题时，按此顺序逐环节检查：**有就抽，没有就跳过继续往下走。**

```
实体(M_ENTITY) → 场景(M_SCENE) → 行为对象(M_ACTOR) → 数据质量(M_QUALITY) → 规则(M_RULE) → 行为(M_BEHAVIOR) → 实体(M_ENTITY)
```

**异常(M_EXCEPTION)贯穿整个流程**：任一环节都可能出现故障/错误/风险/告警。

## 核心规则：每实体独立一套链，尽量不共用

每个 M_ENTITY 独立拥有自己的 Scene/Actor/Quality/Rule/Behavior。不同实体之间尽量不共用任何环节——实体A 的 M_BEHAVIOR 不能同时是实体B 的行为本体，实体A 的 M_RULE 不能跨链约束实体B（除非 B 是 A 的子实体走 R_CONTAINS）。链内可扩展：一个实体可以有多个 M_BEHAVIOR / M_RULE / M_QUALITY。

## 拆解步骤（按顺序检查）

1. **实体(M_ENTITY)** — 客观存在的物理对象/数字对象、核心业务概念（谁/什么被操作）
2. **场景(M_SCENE)** — 业务发生的上下文、环境、时间段（在什么情况下发生）
3. **行为对象(M_ACTOR)** — 执行操作的主体/角色/系统（谁来做）
4. **数据质量(M_QUALITY)** — 衡量标准、指标、评估维度（做得怎么样）
5. **规则(M_RULE)** — 业务逻辑、约束条件、触发策略（按什么规则做）
6. **行为(M_BEHAVIOR)** — 具体动作/操作/流程（做什么）
7. **实体(M_ENTITY)** — 闭环回到实体（行为的产出/影响的目标实体）

## 级联关系构建

| 级联步骤 | 关系类型 | 语义 |
|----------|----------|------|
| 实体 → 场景 | `occursIn` / `hasContext` | 实体在什么场景下 |
| 场景 → 行为对象 | `involves` / `hasParticipant` | 场景中涉及哪些主体 |
| 行为对象 → 数据质量 | `measuredBy` / `evaluatedBy` | 主体行为受什么标准衡量 |
| 数据质量 → 规则 | `constrainedBy` / `governedBy` | 质量标准由什么规则约束 |
| 规则 → 行为 | `governs` / `controls` | 规则控制哪些行为 |
| 行为 → 实体 | `hasResult` / `produces` / `affects` | 行为产出或影响哪些实体 |
| 任意 → 异常 | `mayCause` / `handles` | 异常可能由任意环节触发 |
"""

ONTOLOGY_CASCADE_BRIEF = """# 本体拆解规范（级联顺序）

解析文本时按级联顺序拆解：`实体(M_ENTITY) → 场景(M_SCENE) → 行为对象(M_ACTOR) → 数据质量(M_QUALITY) → 规则(M_RULE) → 行为(M_BEHAVIOR) → 实体`。有就抽，没有跳过。异常(M_EXCEPTION)贯穿全程。
⚠️ **每实体独立一套链**：N 个 M_ENTITY → N 套独立链路，链内可扩展，尽量不跨实体共用 Behavior/Rule/Quality。
关系构建：实体→场景 occursIn/hasContext，场景→行为对象 involves/hasParticipant，行为对象→数据质量 measuredBy/evaluatedBy，数据质量→规则 constrainedBy/governedBy，规则→行为 governs/controls，行为→实体 hasResult/produces，异常→任意 mayCause/handles。"""


ONTOLOGY_EDGE_VALIDATION = """# 边校验建模：ontoL_condition = 边的门控条件

**节点和边分别使用 ontoL_precondition / ontoL_condition，执行字段都是 ontoL_execution**：

| | 节点 | 边 |
|------|------|------|
| **校验** | `ontoL_precondition`：节点自身的合法性校验 | `ontoL_condition`：从 A 走到 B 的门控条件 |
| **执行** | `ontoL_execution`：节点自身的执行动作 | `ontoL_execution`：跨边的途中操作 |

## 核心规则：系统字段使用完整编码

```
推理机执行:
  ① 源节点 ontoL_precondition — 不通过 → 跳过该源节点所有出边
  ② 源节点 ontoL_execution — 执行动作，不参与合法性判断
  ③ 边 ontoL_condition — 不通过 → 仅跳过该边
  ④ 边 ontoL_execution — 执行动作，不参与合法性判断
  ⑤ 目标节点 ontoL_precondition — 不通过 → 仅跳过该边
  ⑥ 目标节点 ontoL_execution — 执行动作，不参与合法性判断
```

## 边校验字段

| 字段 | 等价代码 | 说明 |
|------|----------|------|
| `ontoL_condition` | `if (...)` 校验条件 | 一行 DSL，必须返回 bool |
| `ontoL_condition_val` | 条件求值结果 | 推理机写入：true/false |
| `ontoL_condition_msg` | 日志 | 推理机写入 |
| `ontoL_execution` | 执行动作 | 通过后执行的 DSL，不参与合法性判断 |
| `ontoL_execution_val` | 返回值 | 推理机写入 |
| `ontoL_execution_msg` | 日志 | 推理机写入 |
| `ontoL_description` | 注释 | 节点/边的作用说明 |

## 什么时候写在边上 vs 写在节点上

**写在边上**（跨节点判定，一律走边）：
- "若…则…"、"当…时"、"必须…"、"禁止…"、"不可…"、"建议…" → 边的 `ontoL_condition`
- "应选用…"、"改为…" → 边的 `func`

**写在节点上**（节点自身操作）：
- M_BEHAVIOR 执行前自检 → 节点的 `ontoL_precondition`
- M_BEHAVIOR 执行后写回结果 → 节点的 `func`

## if 条件的 DSL 写法模板

| 条件类型 | DSL（写到边的 ontoL_condition） |
|----------|------------------------------|
| 数值比较 | `$.attr(OP_TEMP_MAX) > 60` |
| 字符串包含 | `[MEDIA_NAME*=氯]` |
| AND 组合 | `$n([MEDIA_NAME*=氯][OP_TEMP_MAX>60]).attr(*)` |
| 不等于 | `$.attr(MATERIAL_SHELL) != S30408` |
| 等于 | `$.attr(MATERIAL_SHELL) = S30408` |
| 属性存在 | `hasProperty:MEDIA_NAME` |
| 引用上游结果 | `$n([ruleId=BL-01]).attr(ontoL_execution_val) = true` |
| 空返回=阻断 | `$n(...).attr(*)` → 空数组=条件不满足 |

## 完整示例：BL-01 氯离子应力腐蚀校验

```
边③ R_VERIFIED_BY: M_ACTOR → M_QUALITY
  ontoL_condition: $n([MEDIA_NAME*=氯][OP_TEMP_MAX>60]).attr(*)
  等价代码: if (介质含氯 AND 温度>60) → enter M_QUALITY
  
边④ R_GOVERNS: M_QUALITY → M_RULE
  ontoL_condition: $.attr(MATERIAL_SHELL) != S30408
  ontoL_execution: $.attr(MATERIAL_SHELL) != S31603
  等价代码: if (筒体!=S30408 && 筒体!=S31603) → enter M_RULE
  
边⑦ R_RAISES: M_QUALITY → M_EXCEPTION
  ontoL_condition: $.attr(MATERIAL_SHELL) = S30408
  等价代码: if (筒体==S30408) → throw MATERIAL_VIOLATION ERROR
  ```
"""
