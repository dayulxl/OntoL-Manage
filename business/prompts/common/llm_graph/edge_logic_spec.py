"""边校验逻辑规范 — ontoL_condition 只校验自身合法性

边用 `ontoL_condition` 字段 = "从 A 走到 B 必须满足什么"。不通过时仅跳过该边，不阻断下游节点。

使用方式:
    from business.prompts.common.llm_graph import EDGE_LOGIC_SPEC
    system_prompt += EDGE_LOGIC_SPEC
"""

EDGE_LOGIC_SPEC = """## 边的执行逻辑 — ontoL_condition 门控

边 = `DSL表达式` 门控，等价于代码里的 `if (条件) { 通过 } else { 跳过 }`。
`ontoL_condition` 写 DSL 表达式（如 `$.attr(key) > N` 或 `$.attr(key).contains("v1,v2")`），推理机作为调用方通过标准接口调用 DSL 翻译器求值：
- 返回 True → 通过，继续走到目标节点
- 返回 False → 仅跳过该边，不影响目标节点

`ontoL_condition` 写在边上 = "从 A 走到 B 必须满足什么"。

**只校验自身，不传导、不级联、不阻断下游。**

```
推理机逐边执行（系统字段使用完整编码）:
  ① 源节点 ontoL_precondition — 不通过 → 跳过该源节点
  ② 源节点 ontoL_execution — 执行动作
  ③ 边 ontoL_condition — 不通过 → 仅跳过该边
  ④ 边 ontoL_execution — 执行动作
  ⑤ 目标节点 ontoL_precondition — 不通过 → 跳过该边
  ⑥ 目标节点 ontoL_execution — 执行动作
```

### 字段对照

| 元素 | 校验字段 | 执行字段 |
|------|----------|----------|
| 节点 | `ontoL_precondition` | `ontoL_execution` |
| 边 | `ontoL_condition` | `ontoL_execution` |

- `ontoL_precondition` / `ontoL_condition` = if 条件，DSL 表达式，返回 bool。不通过标记自身不合法，**不影响其他节点**
- `ontoL_execution` = 执行动作，DSL 表达式，**不参与合法性判断**
- `ontoL_precondition_val` / `ontoL_condition_val` = 推理机写入的求值结果 (true/false)
- `ontoL_precondition_msg` / `ontoL_condition_msg` = 推理机写入的日志
- `ontoL_execution_val` / `ontoL_execution_msg` = 推理机写入的执行结果/日志

## DSL 条件拆分规范

当自然语言中出现 `若...则` / `如果...那么` / `假设...就` / `当...时` 等条件判断句式时，拆分为两级：

| 自然语言部分 | 写到 | 字段 | 作用 |
|-------------|------|------|------|
| 条件子句（若/如果/假设） | 边（关系） | 边的 `ontoL_condition` | 门控——条件不满足时不触发后续 |
| 结果子句（则/那么/就） | 节点 | 节点的 `ontoL_precondition` | 校验——检查当前节点是否合规 |

示例：
```
原文: "如果介质含氯且温度>60℃，则筒体材质不得使用S30408"
  → 边 ontoL_condition: $.attr("MEDIA_NAME").contains("氯,Cl⁻,盐水,海水") AND $.attr("OP_TEMP_MAX") > 60
  → 节点 ontoL_precondition: $.attr("MATERIAL_SHELL").not_().contains("S30408")
```
"""
