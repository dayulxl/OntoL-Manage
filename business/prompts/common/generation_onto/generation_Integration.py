"""本体组装规范 — chat_agent / upload 管道 共享

把「节点生成规范」产出的 entities 和「关系生成规范」产出的 relationships 按级联链顺序组装成完整链条。
这一步在 Step 1（识别节点）和 Step 2（生成边）之后执行。

使用方式:
    from business.prompts import ONTOLOGY_INTEGRATION_SPEC
    system_prompt += ONTOLOGY_INTEGRATION_SPEC
"""

ONTOLOGY_INTEGRATION_SPEC = """# 本体组装规范

将离散的 entities（从节点生成规范产出）和 relationships（从关系生成规范产出）按级联链顺序拼成完整的一条链。

## 一、组装总则

一条业务规范的组装产物 = **1 个 M_ENTITY 的完整链路**（entities + relationships 合并）。
如果规范涉及多个独立实体，拆成多条独立链路分别组装。

## 二、组装顺序（不可打乱）

```
M_ENTITY
  ──→ M_SCENE（原文有？有→接，没有→跳过）
       ──→ M_ACTOR（原文有？有→接，没有→跳过）
            ──→ M_QUALITY（有→全部接上，可多个）
                 ──→ M_RULE（有→全部接上，可多个）
                      ──→ M_BEHAVIOR（有→全部接上，可多个，链内扩展）
                           ──→ M_ENTITY（闭环，行为产出/影响的实体）
旁路: 任意 ──→ M_EXCEPTION（有就挂，不参与主链顺序）
```

## 三、每实体独立一套链，链内可扩展

```
实体A: M_ENTITY_A → M_QUALITY_A → M_RULE_A → M_BEHAVIOR_A1 → 闭环
                                                       → M_BEHAVIOR_A2（链内扩展）

实体B: M_ENTITY_B → M_QUALITY_B → M_RULE_B → M_BEHAVIOR_B → 闭环
```

N 个 M_ENTITY → N 套独立链路。不同实体的节点不共用。

## 四、边连接对照表

| 从 → 到 | 关系类型 | 边的关键属性 |
|----------|----------|------|
| M_ENTITY → M_SCENE | R_CONTAINS | — |
| M_SCENE → M_ACTOR | R_CONTAINS | — |
| 任意 → M_QUALITY | R_VERIFIED_BY | — |
| M_QUALITY → M_RULE | R_GOVERNS | ontoL_condition + ruleId |
| M_RULE → M_BEHAVIOR | R_TRIGGERS | ontoL_condition: ontoL_execution_val=true |
| M_BEHAVIOR → M_ENTITY | R_PRODUCES | — |
| 任意 → M_EXCEPTION | R_RAISES | — |

## 五、组装后产物的检查清单

```
□ 一条完整的级联链（缺环节已跳过）
□ 边上的 ontoL_condition/ontoL_execution 已填写
□ 推理机调用 DSL 拿结果 → 根据结果修改状态或跳过
□ ontoL_precondition 已填写
□ action 已标：new=新增 / modified=修改走审批
□ 链内同类型节点已扩展到位（多个行为/规则/质量）
□ 不同实体的节点没有跨链共用
□ ⚠️ 原始数据节点/边禁止带 copy_version 属性：copy_version 仅供推理机内部使用，写入原图的节点和边不能有这个属性
```

## 六、完整链示例（BL-01）

组装产物 = 1 实体 · 1 质量 · 1 规则 · 2 行为 · 4 边：

```
容器(M_ENTITY)
  │
  │  R_VERIFIED_BY
  │  ontoL_description: "容器选材需通过抗氯离子应力腐蚀校验"
  │
  ▼
抗氯离子应力腐蚀要求(M_QUALITY)
  properties: { 介质关键词:"氯/Cl-/盐水/海水", 温度阈值:"60℃",
                禁止材质:"S30408,S31603", 要求材质:"双相钢,钛材,衬里" }
  │
  │  R_GOVERNS
  │  ontoL_condition: $n([MEDIA_NAME*=氯][OP_TEMP_MAX>60]).attr(*)
  │  ontoL_execution: $.attr(MATERIAL_SHELL) != S31603
  │  ruleId: BL-01
  │  ontoL_description: "if (介质含氯 AND 温度>60) → 进入规则校验"
  │
  ▼
氯离子应力腐蚀校验(M_RULE)
  properties: { ruleId: "BL-01" }
  │
  ├──→ 筒体选材(M_BEHAVIOR)
  │     R_TRIGGERS
  │     ontoL_condition: $n([ruleId=BL-01]).attr(ontoL_execution_val)=true
  │     
  │     ontoL_execution: $.attr(MATERIAL_SHELL, 双相钢)
  │
  └──→ 内件选材(M_BEHAVIOR)
        R_TRIGGERS
        ontoL_condition: $n([ruleId=BL-01]).attr(ontoL_execution_val)=true
        
        ontoL_execution: $.attr(MATERIAL_INTERNAL, 钛材)

跳过: M_SCENE, M_ACTOR, M_EXCEPTION（原文没提）
```

5 节点 · 4 边 · 统一参与推理，DSL 驱动执行

## 七、修改规范（最小原则）

对已生成的本体做修改时：

1. **最小修改** — 只改用户指定的内容，其他不动。改 ont_type 就只改 ont_type，不加 properties
2. **增删不重建** — 新增/删除在已有 entities/relationships 基础上追加/移除，不重写整条链
3. **action 标注** — 已有的改了什么标 "modified"，新增标 "new"。modified 走审批
4. **不自己生成** — 用户没说的环节不补，不凭空造新节点
"""
