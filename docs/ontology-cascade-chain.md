# 本体级联链规范

> **版本**: v1.0
> **生效日期**: 2026-07-21
> **适用范围**: 图建模 / LLM 文本提取 / 推理机执行 / 全自动导入 / 审核审批 / 前端展示

---

## 1. 核心原则

### 1.1 每实体独立一套链

**每个 M_ENTITY 独立拥有自己的完整级联链**，M_SCENE / M_ACTOR / M_QUALITY / M_RULE / M_BEHAVIOR 都是该实体专属的，不同实体之间基本不共用。

```
实体A 的链: M_ENTITY_A → M_SCENE_A → M_ACTOR_A → M_QUALITY_A → M_RULE_A → M_BEHAVIOR_A → M_ENTITY_A
实体B 的链: M_ENTITY_B → M_SCENE_B → M_ACTOR_B → M_QUALITY_B → M_RULE_B → M_BEHAVIOR_B → M_ENTITY_B
```

### 1.2 链内可扩展

每条链内的每个环节可以有**多个同类型本体节点**：

```
实体A 的链:
  M_ENTITY_A ──R_CONTAINS──→ M_SCENE_A
    │
    ├──R_VERIFIED_BY──→ M_QUALITY_1（质量指标A）
    ├──R_VERIFIED_BY──→ M_QUALITY_2（质量指标B）
    ...
    │
    ├──R_GOVERNS──→ M_RULE_1（规则A）
    ├──R_GOVERNS──→ M_RULE_2（规则B）
    ...
    │
    ├──R_TRIGGERS──→ M_BEHAVIOR_1（行为A）
    ├──R_TRIGGERS──→ M_BEHAVIOR_2（行为B）
    └──R_TRIGGERS──→ M_BEHAVIOR_3（行为C）
```

### 1.3 不跨实体共用

- ❌ 实体A 的 M_BEHAVIOR 不能同时是实体B 的行为本体
- ❌ 实体A 的 M_RULE 不能跨链约束实体B（除非实体B 是实体A 的子实体，走 R_CONTAINS 包含关系）
- ❌ 实体A 的 M_QUALITY 不能同时是实体B 的质量约束

---

## 2. 级联链结构

### 2.1 主链

```
M_ENTITY → R_CONTAINS → M_SCENE → R_CONTAINS → M_ACTOR
    → R_VERIFIED_BY → M_QUALITY → R_GOVERNS → M_RULE
    → R_TRIGGERS → M_BEHAVIOR → R_PRODUCES → M_ENTITY（闭环）
```

### 2.2 异常旁路

M_EXCEPTION + R_RAISES 贯穿全程，不参与主链顺序，作为旁路挂载到任意环节：

```
M_RULE ──R_RAISES──→ M_EXCEPTION
M_BEHAVIOR ──R_RAISES──→ M_EXCEPTION
M_QUALITY ──R_RAISES──→ M_EXCEPTION
```

文档中未提及异常则不强行创建。

### 2.3 步骤定义

| 步骤 | 类型 | 含义 | 入边 | 出边 |
|:--:|------|------|------|------|
| 1 | M_ENTITY | 客观存在的对象/核心业务概念 | — | R_CONTAINS → M_SCENE |
| 2 | M_SCENE | 业务发生的上下文/环境 | ← R_CONTAINS | R_CONTAINS → M_ACTOR |
| 3 | M_ACTOR | 执行操作的主体/角色 | ← R_CONTAINS | R_VERIFIED_BY → M_QUALITY |
| 4 | M_QUALITY | 衡量标准/质量指标 | ← R_VERIFIED_BY | R_GOVERNS → M_RULE |
| 5 | M_RULE | 业务逻辑/约束条件 | ← R_GOVERNS | R_TRIGGERS → M_BEHAVIOR |
| 6 | M_BEHAVIOR | 具体动作/操作 | ← R_TRIGGERS | R_PRODUCES → M_ENTITY |
| 7 | M_ENTITY | 闭环回到实体（行为产物） | ← R_PRODUCES | — |

### 2.4 关系映射速查

| 起点 → 终点 | 关系类型 | 说明 |
|------------|----------|------|
| 实体 → 场景 | R_CONTAINS | 实体存在于场景中 |
| 场景 → 行为主体 | R_CONTAINS | 场景包含行为参与者 |
| 行为主体 → 质量 | R_VERIFIED_BY | 行为主体由质量指标验证 |
| 质量 → 规则 | R_GOVERNS | 规则约束数据质量标准 |
| 规则 → 行为 | R_TRIGGERS | 规则触发行为执行 |
| 行为 → 实体 | R_PRODUCES | 行为产出/生成实体结果 |
| 行为 → 行为 | R_TRIGGERS | 前一行为触发后一行为（流程流转） |
| 任意 → 异常 | R_RAISES | 异常/告警抛出 |
| 实体 → 实体 | R_CONTAINS | 子实体归属（组成关系） |
| 实体 → 外部 | R_CALLS / R_DEPENDS_ON | 调用/依赖外部 |

---

## 3. LLM 生成规则

### 3.1 实体识别阶段（Step 1）

- 每识别到一个独立实体，就为它分配完整的 ont_type 套件
- **有就抽，没有跳过**：文本中有什么就提取什么，不强行补全
- 同一篇文档中识别到多个独立实体时，为每个实体分别建一套链
- 每个实体标注 `action`：`"new"`（图中不存在）或 `"modified"`（图中已有，需更新）

### 3.2 图谱构建阶段（Step 2）

- 严格按级联链顺序拼接关系
- N 个 M_ENTITY → N 套独立链路
- 链内每个环节可扩展多个同类型节点
- 增量补链：图中已有的节点/边原样保留，只补缺失环节
- 关系 type 为 10 种 R_* 之一（所有边统一参与推理，不按前缀路由）

### 3.3 全自动导入

- **新增数据**（action="new"）：直接入库
- **修改数据**（action="modified"）：写入审核表 `ontol_audit_log`，走人工审批流程
- 审批通过后才写入图数据库

---

## 4. 展示规范

### 4.1 上传页 AI 解析结果

解析结果按**实体→链**分组展示，每个实体显示其完整的级联链路：

```
┌─────────────────────────────────────────────────────────┐
│ 🏷️ 实体 #1: 华能XX火电厂  [M_ENTITY]  🆕 新增           │
│   M_ENTITY → M_SCENE → M_ACTOR → M_QUALITY            │
│           → M_RULE → M_BEHAVIOR → M_ENTITY（闭环）      │
│                                                         │
│   场景: 火力发电场景 [M_SCENE]  🆕                       │
│   主体: 运行人员 [M_ACTOR]  🆕                           │
│   质量: 排放达标要求 [M_QUALITY]  🆕                     │
│   规则: 排放标准GB13223 [M_RULE]  🔄 修改               │
│   行为: 烟气脱硫处理 [M_BEHAVIOR]  🆕                    │
│   行为: 废水处理 [M_BEHAVIOR]  🆕                        │
│         ↑ 链内扩展：同一实体可有多个行为                  │
└─────────────────────────────────────────────────────────┘
```

### 4.2 审核审批页

审批弹窗中同样按级联链分组展示待审批的实体：

- 标记 🆕 新增 / 🔄 修改
- 修改的数据高亮显示变更前后对比
- 审批按钮仅对 `action="modified"` 的审核记录显示

### 4.3 图编辑器侧边栏

节点/边属性已按三层分组展示（BasicProps / ontoProps / DynamicProps），详见 [property-layer-spec.md](property-layer-spec.md)。级联链关系可通过 `ont_type` 追溯到所属实体。

---

## 5. 增量补链机制

全自动导入时，如果图中已有部分数据：

```
图中已有: M_ENTITY_A → M_SCENE_A → M_ACTOR_A
文档新增: M_QUALITY_A, M_RULE_A, M_BEHAVIOR_A

→ 只补建缺失的 M_QUALITY_A / M_RULE_A / M_BEHAVIOR_A 及关联边
→ 已有的 M_ENTITY_A / M_SCENE_A / M_ACTOR_A 不动
→ 新建节点归入实体A 的链内，不新建实体A 本身
```

---

## 6. 相关文件索引

| 文件 | 作用 |
|------|------|
| [business/upload/prompts/step1_entity_classify.py](../business/upload/prompts/step1_entity_classify.py) | Step 1a 实体分类 prompt — 含级联链 + action 字段 |
| [business/upload/prompts/step1_relation_extract.py](../business/upload/prompts/step1_relation_extract.py) | Step 1b 关系提取 prompt — 含级联链关系约束 |
| [business/upload/prompts/step2_graph_construction.py](../business/upload/prompts/step2_graph_construction.py) | Step 2 图谱构建 prompt — 含完整级联链 + 链内扩展规则 |
| [business/upload/prompts/legacy.py](../business/upload/prompts/legacy.py) | 兼容旧接口的 prompt |
| [webAPP/templates/pages/upload.html](../webAPP/templates/pages/upload.html) | 上传页 — AI 编辑对话含级联链规范 + 实体链列表展示 |
| [webAPP/templates/pages/audit_log.html](../webAPP/templates/pages/audit_log.html) | 审核页 — 审批弹窗按级联链展示 |
| [CLAUDE.md](../CLAUDE.md) | 主文档 — §本体拆解规范 含级联链 |
| [docs/edge-relation-types.md](edge-relation-types.md) | 10 种边关系完整定义 |
| [docs/edge-reasoning-mode.md](edge-reasoning-mode.md) | 推理模式规范 |
| [docs/edge-validation-modeling.md](edge-validation-modeling.md) | 本体校验建模规范 — 校验逻辑写在节点和边上 |

---

> **维护者**: 开发团队
> **关联规范**: [[docs/edge-relation-types.md]] [[docs/edge-reasoning-mode.md]] [[docs/property-layer-spec.md]] [[CLAUDE.md]]
