"""关系（边）生成规范 — chat_agent / upload 管道 共享

从已识别的实体列表生成关系（edges），包括边校验字段、DSL 写法。所有边统一参与推理。
只输出 relationships，不包含 entities。

使用方式:
    from business.prompts import ONTOLOGY_RELATION_SPEC
    system_prompt += ONTOLOGY_RELATION_SPEC
"""

ONTOLOGY_RELATION_SPEC = """# 关系（边）生成规范

从已识别的实体列表生成边。**只输出 relationships，不输出 entities。**

## 一、核心原则

1. **边 = if 条件** — ontoL_condition 写在边上 = "从 A 走到 B 必须满足什么"
2. **所有边统一参与推理** — 推理机不区分边类型，所有边都会经过推理机处理
3. **每条业务规范对应一套独立的边** — 不同实体的边不跨链

## 二、关系类型速查（10 种，不可自创）

| 关系 | 目标 | 边的 if 语义 |
|------|------|----------|
| R_GOVERNS | M_RULE | if (合规) → 规则生效 |
| R_TRIGGERS | M_BEHAVIOR | if (满足触发条件) → 执行行为 |
| R_CONTAINS | M_SCENE/M_ACTOR | if (可以包含) → 进入场景 |
| R_VERIFIED_BY | M_QUALITY | if (通过校验) → 质量达标 |
| R_PRODUCES | M_ENTITY | if (执行完成) → 产出结果 |
| R_RAISES | M_EXCEPTION | if (违规) → 抛出异常 |
| R_INSTANTIATES | 任意 | 实例化/套用 |
| R_CALLS | 任意 | 调用关系 |
| R_DEPENDS_ON | 任意 | 依赖关系 |
| R_GENERATES | 任意 | 生成关系 |

## 三、边的校验字段

| 字段 | 等价代码 | 说明 | 谁写 |
|------|----------|------|------|
| `ontoL_condition` | `if (...)` 校验条件 | 一行 DSL，校验是否合法 | 建模时写入 |
| `ontoL_condition_val` | 条件求值结果 | true/false | 推理机写入 |
| `ontoL_condition_msg` | 日志 | 为什么通过/不通过 | 推理机写入 |
| `ontoL_execution` | 执行动作 | 通过后执行的 DSL，一行 | 建模时写入 |
| `ontoL_execution_val` | 执行返回值 | — | 推理机写入 |
| `ontoL_execution_msg` | 日志 | 做了什么操作 | 推理机写入 |
| `ruleId` | 引用规范 | BL-01 / GB-13223 | 建模时写入 |
| `ontoL_description` | 注释 | 边的作用说明 | 建模时写入 |

## 四、边的执行逻辑 — ontoL_condition 只校验自身

ontoL_condition 写在边上 = "从 A 走到 B 必须满足什么"。**只校验自身，不传导、不级联。**

```
推理机执行:
  ① 源节点 ontoL_precondition — 不通过 → 跳过该源节点所有出边
  ② 源节点 ontoL_execution — 执行动作，不参与合法性判断
  ③ 边 ontoL_condition — 不通过 → 仅跳过该边
  ④ 边 ontoL_execution — 执行动作，不参与合法性判断
  ⑤ 目标节点 ontoL_precondition — 不通过 → 仅跳过该边
  ⑥ 目标节点 ontoL_execution — 执行动作，不参与合法性判断
```

## 五、条件句拆分规范（强制）

当自然语言中出现 `若...则` / `如果...那么` / `假设...就` / `当...时` / `一旦...就` 等条件判断句式时，**必须拆分为边 ontoL_condition + 节点 ontoL_precondition 两级**：

| 部分 | 对应图元素 | DSL 位置 | 作用 |
|------|-----------|---------|------|
| 条件子句（若/如果/假设） | 边（关系） | 边的 `ontoL_condition` | 门控——条件不满足时不触发后续推理 |
| 结果子句（则/那么/就） | 节点（M_RULE / M_QUALITY） | 节点的 `ontoL_precondition` | 校验——检查当前节点是否合规 |

**示例**：原文 *若介质含氯且温度 ≥ 60℃，则筒体禁选奥氏体不锈钢*

拆分为：
1. 建一条 **R_GOVERNS** 边（QUALITY → RULE），边 `ontoL_condition` 写条件：
   ```
   $n(#上游节点ID).attr("MEDIA_NAME").contains("Cl,Cl⁻,氯,盐水,海水") AND $n(#上游节点ID).attr("OP_TEMP_MAX") >= 60
   ```
2. 建一个 **M_RULE** 节点（如 "材质选型规则"），节点 `ontoL_precondition` 写结果：
   ```
   $.attr("MATERIAL_SHELL").not_().contains("S30408,S31603")
   ```

> 条件不满足 → 边 `ontoL_condition` 返回 false → 关系不合法，推理链阻断，不会走到下游节点。
> 条件满足 → 关系合法 → 继续走到 RULE 节点 → 节点 `ontoL_precondition` 校验本体对象是否合法。

## 六、DSL 链式写法规范（写到边的 ontoL_condition/ontoL_execution）

### 链式语法

`$.` = 当前节点 JSON 对象。链式方法操作 JSON → 返回 JSON → 下一步继续。
任何一步返回 `False` → 函数阻断。

| 条件类型 | DSL 链式写法 | 等价代码 |
|----------|-------------|----------|
| 属性包含任一关键词 | `$.attr("MEDIA_NAME").contains("氯,Cl⁻,盐水,海水")` | `if ("氯" in media_name or ...)` |
| 数值大于 | `$.attr("OP_TEMP_MAX") > 60` | `if (temp > 60)` |
| 数值小于 | `$.attr("OP_TEMP_MAX") < 120` | `if (temp < 120)` |
| 等于 | `$.attr("MATERIAL_SHELL") = "S30408"` | `if (material == "S30408")` |
| 不等于 | `$.attr("MATERIAL_SHELL") != "S30408"` | `if (material != "S30408")` |
| 属性存在 | `$.has("email")` | `if ("email" in node)` |
| 属性不存在→阻断 | `$.attr("bad_key")` | `if (node.bad_key is None) return false` |

### AND / OR 组合（空格包围，AND 优先级高于 OR）

```
$.attr("MEDIA_NAME").contains("氯,Cl⁻,盐水,海水") AND $.attr("OP_TEMP_MAX") > 60
```

| 分隔符 | 逻辑 | 示例 |
|--------|:--:|------|
| ` AND ` / ` and ` | 全部 True 才 True | `A>1 AND B>2` |
| ` OR ` / ` or ` | 任一 True 即 True | `A>1 OR B>2` |

**分隔符规范**：只认纯大写 ` AND ` / ` OR ` 和纯小写 ` and ` / ` or `，混合大小写（And/aNd/oR）不识别。必须有空格包围。

## 六、输出格式（relationships 数组）

```json
{
  "relationships": [
    {
      "type": "R_VERIFIED_BY",
      "start_node_id": "实体A", "end_node_id": "实体B",
      "action": "new",
      "properties": {
        "ontoL_description": "从原文推断的关系说明"
      }
    },
    {
      "type": "R_GOVERNS",
      "start_node_id": "质量约束", "end_node_id": "规则校验",
      "action": "new",
      "properties": {
        "ontoL_condition": "$.attr(\"MEDIA_NAME\").contains(\"氯,Cl⁻,盐水,海水\") AND $.attr(\"OP_TEMP_MAX\") > 60",
	        "ruleId": "BL-01",
        "ontoL_description": "if (介质名称含氯/Cl⁻/盐水/海水 AND OP_TEMP_MAX>60) → 进入规则校验"
      }
    },
    {
      "type": "R_TRIGGERS",
      "start_node_id": "规则校验", "end_node_id": "行为",
      "action": "new",
      "properties": {
        "ontoL_condition": "$n([ruleId=BL-01]).attr(ontoL_execution_val) = true",
	        "ontoL_description": "if (规则通过) → 执行行为"
      }
    }
  ]
}
```

## 七、示例（BL-01，仅 relationships）

4条边:
```json
{
  "relationships": [
    {"type": "R_VERIFIED_BY", "start_node_id": "容器", "end_node_id": "抗氯离子应力腐蚀要求", "action": "new",
     "properties": {"ontoL_description": "容器选材需通过抗氯离子应力腐蚀校验"}},
    {"type": "R_GOVERNS", "start_node_id": "抗氯离子应力腐蚀要求", "end_node_id": "氯离子应力腐蚀校验", "action": "new",
     "properties": {"ontoL_condition": "$.attr(\"MEDIA_NAME\").contains(\"氯,Cl⁻,盐水,海水\") AND $.attr(\"OP_TEMP_MAX\") > 60", "ruleId": "BL-01", "ontoL_description": "if (介质名称含氯/Cl⁻/盐水/海水 AND OP_TEMP_MAX>60) → 进入规则校验"}},
    {"type": "R_TRIGGERS", "start_node_id": "氯离子应力腐蚀校验", "end_node_id": "筒体选材", "action": "new",
     "properties": {"ontoL_condition": "$.attr(\"ontoL_execution_val\") = true", "ontoL_description": "if (规则通过) → 执行筒体选材"}},
    {"type": "R_TRIGGERS", "start_node_id": "氯离子应力腐蚀校验", "end_node_id": "内件选材", "action": "new",
     "properties": {"ontoL_condition": "$.attr(\"ontoL_execution_val\") = true", "ontoL_description": "if (规则通过) → 执行内件选材"}}
  ]
}
```

四条边统一参与推理，推理机调用 DSL 拿结果 → 根据结果修改状态或跳过。
"""
