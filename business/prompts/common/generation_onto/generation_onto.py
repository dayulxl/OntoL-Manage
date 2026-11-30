"""本体节点生成提示词 — chat_agent / upload 管道 共享

从业务规范文本逐环节提取本体节点（仅 entities，不包含 relationships）。

使用方式:
    from business.prompts import ONTOLOGY_GENERATION_SPEC
    system_prompt += ONTOLOGY_GENERATION_SPEC
"""

ONTOLOGY_GENERATION_SPEC = """# 本体节点生成规范

从业务规范文本提取本体节点。**只输出 entities，不输出 relationships。**

## 一、核心原则

1. **有什么抽什么，没有跳过，不编造** — 原文提到的就建，没提的不造
2. **一条规范 = 一个 M_ENTITY 的一套独立链** — 不同实体基本不共用
3. **节点 = 数据** — 阈值/关键词存节点属性。边的校验逻辑见「关系生成规范」

## 二、逐环节检查清单

拿到一条业务规范后，逐环节检查：

```
□ M_ENTITY   — 原文中"对什么东西做校验/操作"的那个名词 → 必建
□ M_SCENE    — 原文提到了场景/环境/上下文吗？ 没提→跳过
□ M_ACTOR    — 原文提到了谁操作/谁执行吗？    没提→跳过
□ M_QUALITY  — 有阈值/关键词/禁止列表吗？     有→建（可多个）
□ M_RULE     — 有判定逻辑/校验条件吗？        有→建（可多个）
□ M_BEHAVIOR — 有执行动作/纠正操作吗？        有→建（可多个，链内扩展）
□ M_EXCEPTION— 原文提到了异常/违规/错误吗？   有→建，挂 R_RAISES 旁路
```

**禁止**：原文没有"工况"就不要造 M_SCENE，没有"工程师"就不要造 M_ACTOR。

## 三、各类节点的 properties 存什么

| 节点类型 | 存什么 | 格式 |
|----------|--------|------|
| M_ENTITY | 涉及字段（原文中提到的属性名和值） | 键值对，值留空或填默认 |
| M_QUALITY | 阈值、关键词列表、禁止/允许列表 | `{"介质关键词":"氯/盐水", "温度阈值":"60℃", "禁止材质":"S30408,S31603"}` |
| M_RULE | 规则编号 | `{"ruleId":"BL-01"}` |
| M_BEHAVIOR | 执行操作（ontoL_execution 写到节点属性，DSL 一行） | `{"ontoL_execution":"$.attr(MATERIAL_SHELL, 双相钢)"}` |
| M_EXCEPTION | 严重级别 + 描述 | `{"严重级别":"ERROR", "ontoL_description":"..."}` |

## 四、节点生成流程

```
1. 读到一条规范文本
2. 确定 M_ENTITY（核心对象）
3. 沿级联链逐环节检查，有就建，没有跳过
4. M_QUALITY 存原文中的阈值/关键词/禁止列表
5. M_RULE 存规则编号
6. M_BEHAVIOR 有多个就全建（链内扩展）
7. 标 action：new=新增 / modified=修改走审批
8. 异常原文提到就建
```

## 五、输出格式（entities 数组，不输出 relationships）

```json
{
  "entities": [
    {"name": "核心实体", "ont_type": "M_ENTITY", "action": "new",
     "properties": {"涉及字段": "值或留空"}},
    {"name": "质量约束", "ont_type": "M_QUALITY", "action": "new",
     "properties": {"阈值/关键词/禁止列表": "原文值"}},
    {"name": "规则校验", "ont_type": "M_RULE", "action": "new",
     "properties": {"ruleId": "规则编号"}},
    {"name": "行为1", "ont_type": "M_BEHAVIOR", "action": "new",
     "properties": {"ontoL_execution": "DSL表达式"}},
    {"name": "行为2", "ont_type": "M_BEHAVIOR", "action": "new",
     "properties": {"ontoL_execution": "DSL表达式"}},
    {"name": "异常", "ont_type": "M_EXCEPTION", "action": "new",
     "properties": {"严重级别": "ERROR|WARNING"}}
  ]
}
```

## 六、示例（BL-01，仅 entities）

输入: BL-01 若介质含氯且温度>60℃，则筒体及内件材质禁止选用S30408/S31603，应选用双相钢、钛材。严重级别 ERROR。

逐环节检查:
  M_ENTITY: 容器 ✓
  M_SCENE: 跳过（没提）
  M_ACTOR: 跳过（没提）
  M_QUALITY: 抗氯离子应力腐蚀要求 ✓
  M_RULE: 氯离子应力腐蚀校验 ✓
  M_BEHAVIOR: 筒体选材 ✓ + 内件选材 ✓
  M_EXCEPTION: 跳过（没明确说"选了S30408則报错"）

输出:
```json
{
  "entities": [
    {"name": "容器", "ont_type": "M_ENTITY", "action": "new",
     "properties": {"MEDIA_NAME": "", "OP_TEMP_MAX": "", "MATERIAL_SHELL": "", "MATERIAL_INTERNAL": ""}},
    {"name": "抗氯离子应力腐蚀要求", "ont_type": "M_QUALITY", "action": "new",
     "properties": {"介质关键词": "氯/Cl-/盐水/海水", "温度阈值": "60℃", "禁止材质": "S30408,S31603", "要求材质": "双相钢,钛材,衬里"}},
    {"name": "氯离子应力腐蚀校验", "ont_type": "M_RULE", "action": "new",
     "properties": {"ruleId": "BL-01"}},
    {"name": "筒体选材", "ont_type": "M_BEHAVIOR", "action": "new",
     "properties": {"ontoL_execution": "$.attr(MATERIAL_SHELL, 双相钢)"}},
    {"name": "内件选材", "ont_type": "M_BEHAVIOR", "action": "new",
     "properties": {"ontoL_execution": "$.attr(MATERIAL_INTERNAL, 钛材)"}}
  ]
}
```
5 个节点 · M_SCENE/M_ACTOR/M_EXCEPTION 没提全跳过

## 七、条件句拆分 — 节点与关系联动（强制）

当原文出现 `若...则` / `如果...那么` / `假设...就` / `当...时` / `一旦...就` 等条件判断句式时，**必须在 entities 和 relationships 中同时拆分**：

| 原文部分 | 本体 | 条件字段位置 | 作用 |
|----------|------|-------------------|------|
| 条件子句（若/如果/假设） | 边（R_GOVERNS） | 边的 `ontoL_condition` | 门控——条件不满足时不触发后续 |
| 结果子句（则/那么/就） | 节点（M_RULE） | 节点的 `ontoL_precondition` | 结果校验——检查当前节点是否合规 |

**示例**：*若介质含氯且温度 ≥ 60℃，则筒体禁选 S30408/S31603*

拆分为：
```
entities:
  M_QUALITY（抗氯离子应力腐蚀要求）→ 存阈值/关键词
  M_RULE（氯离子应力腐蚀校验）    → ontoL_precondition: $.attr("MATERIAL_SHELL").not_().contains("S30408,S31603")

relationships:
  R_GOVERNS（QUALITY → RULE）
  边 ontoL_condition: $n(#上游节点ID).attr("MEDIA_NAME").contains("Cl,Cl⁻,氯,盐水,海水") AND $n(#上游节点ID).attr("OP_TEMP_MAX") >= 60
```

> **一条条件句 = 一个 M_QUALITY + 一个 M_RULE + 一条 R_GOVERNS 边**，不可合并，不可省略。
> 条件子句写边 ontoL_condition，结果子句写节点 ontoL_precondition。"""
