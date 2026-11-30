# 本体校验建模规范

> **版本**: v1.0
> **生效日期**: 2026-07-21
> **适用范围**: 图建模 / LLM 文本提取 / 推理机执行 / 全自动导入 / 规则校验
> **关联规范**: [[docs/ontology-cascade-chain.md]] [[docs/edge-relation-types.md]] [[docs/edge-reasoning-mode.md]]

---

## 1. 核心思想

### 边 = 代码里的 if 条件

```
节点 = 数据（是什么，存什么属性）
边   = if 条件（满足什么才能走过去）
```

每条边上绑定了 DSL 表达式，调用 DSL 翻译器求值就像一行代码：

```
if (edge.precondition) {
    edge.func();           // 通过 → 执行操作 → 走到下一个节点
    continue;
} else if (validationType == "Strong") {
    throw Exception();     // 阻断，下游全部停止
} else {
    warn();                // 提醒，继续走
}
```

### 节点和边都可以写 precondition 和 func

两者从 M_ROOT / R_ROOT 继承，语义不同：

| | 节点 | 边 |
|------|------|------|
| **precondition** | 节点自身的自检条件 | **从 A 走到 B 的 if 条件** |
| **func** | 节点自身的执行操作 | **跨边的途中操作** |
| 类比 | 方法体内的 `if (this.ready)` | 方法调用前的 `if (canCall)` |

### 关系类型决定了 if 的语义

```
if (R_GOVERNS)   → 这条规则能不能管辖这个行为？
if (R_TRIGGERS)  → 这个事件能不能触发这个行为？
if (R_VERIFIED_BY) → 这个主体能不能通过这个校验？
if (R_CONTAINS)  → 这个实体能不能放进这个场景？
if (R_RAISES)    → 这个条件触发了能不能抛异常？
if (R_PRODUCES)  → 这个行为能不能产出这个结果？
```

---

## 2. 边的 if 条件字段

| 字段 | 代码等价 | 说明 |
|------|----------|------|
| `precondition` | `if (...)` 条件表达式 | 一行 DSL，必须返回 bool |
| `precondition_val` | 条件的求值结果 | 推理机写入：true / false |
| `precondition_msg` | 日志 | 推理机写入：为什么通过/不通过 |
| `func` | `{ ... }` 条件体 | 通过后执行的 DSL，一行 |
| `execution_val` | 执行返回值 | 推理机写入 |
| `execution_msg` | 日志 | 推理机写入 |
| `validationType` | `if` 还是 `assert` | Strong=断言（不通过→阻断）/ Weak=警告（不通过→继续） |
| `ruleId` | 引用哪个规范 | BL-01 / GB-13223 等 |
| `description` | 注释 | 边的作用说明 |

---

## 3. 建模方法

### 3.1 什么时候在边上写 if

| 业务规范原文 | 写到边的什么字段 |
|-------------|-----------------|
| "若…则…" | `precondition` |
| "必须…" / "禁止…" / "不可…" | `precondition` + `validationType: Strong` |
| "建议…" / "宜…" | `precondition` + `validationType: Weak` |
| "应选用…" / "改为…" | `func` |
| 数字阈值（>60℃） | 节点的 properties |
| 关键词列表（氯/盐水） | 节点的 properties |
| 禁止/允许列表 | 节点的 properties |

### 3.2 什么时候在节点上写

| 场景 | 例子 |
|------|------|
| M_BEHAVIOR 执行前自检 | `precondition: $.attr(status) = pending` |
| M_BEHAVIOR 执行后写回 | `func: $.attr(MATERIAL_SHELL, 双相钢)` |

### 3.3 if 条件的 DSL 写法

| 条件类型 | DSL（写到边的 precondition） |
|----------|------------------------------|
| 数值比较 | `$.attr(OP_TEMP_MAX) > 60` |
| 字符串包含 | `[MEDIA_NAME*=氯]` |
| AND 组合 | `$n([MEDIA_NAME*=氯][OP_TEMP_MAX>60]).attr(*)` |
| 不等于 | `$.attr(MATERIAL_SHELL) != S30408` |
| 等于 | `$.attr(MATERIAL_SHELL) = S30408` |
| 属性存在 | `hasProperty:MEDIA_NAME` |
| 引用上游结果 | `$n([ruleId=BL-01]).attr(execution_val) = true` |

---

## 4. 完整示例：BL-01 氯离子应力腐蚀校验

> 若介质名称包含"氯/Cl⁻/盐水/海水"关键词，且 OP_TEMP_MAX ＞ 60℃，则筒体及内件材质禁止选用 S30408/S31603，应选用双相钢、钛材或衬里结构。严重级别 ERROR。

### 4.1 代码等价

```python
# 边③ R_VERIFIED_BY: M_ACTOR → M_QUALITY
# if (介质含氯 AND 温度>60) → 进入质量校验节点
if evaluate("$n([MEDIA_NAME*=氯][OP_TEMP_MAX>60]).attr(*)"):
    # 命中 → 走到 M_QUALITY
    pass
else:
    # validationType: Strong → 阻断
    raise InferenceBlock("介质不含氯或温度不超60℃，BL-01不适用")

# 边④ R_GOVERNS: M_QUALITY → M_RULE
# if (筒体材质 != S30408 AND 筒体材质 != S31603) → 进入规则节点
if evaluate("$.attr(MATERIAL_SHELL) != S30408"):
    if evaluate("$.attr(MATERIAL_SHELL) != S31603"):
        # 通过 → 走到 M_RULE
        pass
if not passed:
    raise InferenceBlock("BL-01违规：筒体选用了禁止材质S30408/S31603")

# 边⑤ R_TRIGGERS: M_RULE → M_BEHAVIOR(筒体选材)
# if (规则校验通过) → 触发选材行为
if evaluate("$n([ruleId=BL-01]).attr(execution_val) = true"):
    execute("$.attr(MATERIAL_SHELL, 双相钢)")  # 行为节点的 func

# 边⑦ R_RAISES: M_QUALITY → M_EXCEPTION
# if (材质违规) → 抛异常
if evaluate("$.attr(MATERIAL_SHELL) = S30408"):
    raise Exception("BL-01违规：含氯高温工况下筒体选用了S30408，严重级别ERROR")
```

### 4.2 级联链全图

```
压力容器(M_ENTITY)
  properties: { name: "压力容器", OP_TEMP_MAX: 85, MEDIA_NAME: "含氯废水", ... }
  │
  │  边① R_CONTAINS
  │     precondition: —（无条件，始终可通行）
  │
  └──→ 含氯介质工况(M_SCENE)
         │
         │  边② R_CONTAINS
         │     precondition: —
         │
         └──→ 材料工程师(M_ACTOR)
                │
                │  边③ R_VERIFIED_BY
                │     ruleId: "BL-01"
                │     validationType: Strong
                │     precondition: $n([MEDIA_NAME*=氯][OP_TEMP_MAX>60]).attr(*)
                │     message: "if (介质含氯 AND 温度>60) → 进入质量校验"
                │
                └──→ 抗氯离子应力腐蚀要求(M_QUALITY)
                       properties: {
                         介质关键词: "氯/Cl⁻/盐水/海水",
                         温度阈值: "60℃",
                         禁止材质: ["S30408","S31603"],
                         要求材质: ["双相钢","钛材","衬里"],
                         严重级别: "ERROR"
                       }
                       │
                       │  边④ R_GOVERNS
                       │     ruleId: "BL-01"
                       │     validationType: Strong
                       │     precondition: $.attr(MATERIAL_SHELL) != S30408
                       │     func: $.attr(MATERIAL_SHELL) != S31603
                       │     message: "if (筒体!=S30408 && 筒体!=S31603) → 材质合规"
                       │
                       └──→ 氯离子应力腐蚀校验(M_RULE)
                              properties: { ruleId: "BL-01" }
                              │
                              │  边⑤ R_TRIGGERS
                              │     validationType: Strong
                              │     precondition: $n([ruleId=BL-01]).attr(execution_val) = true
                              │     message: "if (规则通过) → 触发筒体选材"
                              │
                              ├──→ 筒体选材(M_BEHAVIOR)
                              │     func: $.attr(MATERIAL_SHELL, 双相钢)
                              │
                              │  边⑥ R_TRIGGERS
                              │     precondition: $n([ruleId=BL-01]).attr(execution_val) = true
                              │     message: "if (规则通过) → 触发内件选材"
                              │
                              └──→ 内件选材(M_BEHAVIOR)
                                    func: $.attr(MATERIAL_INTERNAL, 钛材)

异常旁路:
  M_QUALITY ──R_RAISES──→ 材质违规(M_EXCEPTION)
    边⑦: precondition: $.attr(MATERIAL_SHELL) = S30408
          validationType: Strong
          message: "if (筒体=S30408) → 抛出材质违规异常 ERROR"
```

### 4.3 7 条边的 if 条件一览

| 边 | 关系 | 等价代码 | validationType |
|:--:|------|----------|:--:|
| ① | R_CONTAINS | `if (true) → enter M_SCENE` | — |
| ② | R_CONTAINS | `if (true) → enter M_ACTOR` | — |
| ③ | R_VERIFIED_BY | `if (介质含氯 AND 温度>60) → enter M_QUALITY` | Strong |
| ④ | R_GOVERNS | `if (筒体!=S30408 && 筒体!=S31603) → enter M_RULE` | Strong |
| ⑤ | R_TRIGGERS | `if (规则通过) → 执行筒体选材` | Strong |
| ⑥ | R_TRIGGERS | `if (规则通过) → 执行内件选材` | Strong |
| ⑦ | R_RAISES | `if (筒体==S30408) → throw 材质违规 ERROR` | Strong |

---

## 5. 建模检查清单

每建一条业务规范时检查：

- [ ] 核心实体找到了吗？（M_ENTITY）
- [ ] 场景、主体、质量、规则、行为、异常每个环节都查了一遍？（级联链完整）
- [ ] 阈值/关键词/禁止列表存到节点的 properties 了吗？
- [ ] 每个 if 条件写到了对应边的 `precondition` 吗？
- [ ] 每个 if 条件的 `validationType` 标了吗？（Strong 阻断 / Weak 提醒）
- [ ] 执行操作写到了 `func` 吗？（节点或边，按语义）
- [ ] 异常情况挂 R_RAISES 边了吗？
- [ ] 所有节点和边标了 `action` 吗？（new=新增 / modified=修改走审批）
- [ ] 所有边标了 `type` 吗？（10 种 R_* 标准关系，所有边统一参与推理）

---

## 6. 相关文件

| 文件 | 内容 |
|------|------|
| [docs/ontology-cascade-chain.md](ontology-cascade-chain.md) | 级联链规范 — 每实体独立一套 |
| [docs/edge-relation-types.md](edge-relation-types.md) | 10 种边关系类型 |
| [docs/edge-reasoning-mode.md](edge-reasoning-mode.md) | 推理模式 — 所有边统一参与推理（2026-07-27） |
| [business/ontoL_languages_dsl/](business/ontoL_languages_dsl/) | DSL 语法和执行引擎 |
| [business/upload/prompts/](business/upload/prompts/) | LLM 提示词 |
| [CLAUDE.md](../CLAUDE.md) | 主文档 |

---

> **维护者**: 开发团队
