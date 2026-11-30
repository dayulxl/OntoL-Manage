"""节点关键属性规范 — ontoL_precondition / ontoL_execution / ontoL_cost / M_ENTITY 静态属性。全局共享。"""

NODE_KEY_PROPS = """# 节点关键属性

### ontoL_precondition（前置校验 — 校验自身合法性）
节点属性 `ontoL_precondition` 表示该节点**自身是否合法**的校验条件。写 **DSL 表达式**（OntoL_languages_dsl 语法）：
- 适用类型：**M_BEHAVIOR**（行为节点）、**M_RULE**（规则节点）、**M_QUALITY**（质量约束）
- 从文档中找到"需要校验什么条件"→ 翻译为 DSL
- 示例：
  ```
  $.attr("OP_TEMP_MAX") > 60
  $.attr("MATERIAL_SHELL").not_().contains("S30408,S31603")
  ```
- **ontoL_precondition 只校验自身合法性，不传导、不级联。** 不通过仅跳过该节点，不产卡片，不影响其他节点（跟 09 无关，09 留给公理推理）。

### ontoL_execution（执行动作）
节点属性 `ontoL_execution` 表示该节点要执行的**动作/函数**。写 **DSL 表达式**：
- 适用类型：**M_BEHAVIOR**（行为节点必填）、**M_RULE**（规则节点可选）
- 执行结果由推理机写入 `ontoL_execution_val`（执行结果）和 `ontoL_execution_msg`（返回信息）
- **ontoL_execution 不参与合法性判断**，无论成功失败都不影响推理流程

### ontoL_cost（资源消耗）
**M_BEHAVIOR**（行为）节点的 `ontoL_cost` 属性表示执行该动作所消耗的资源。大模型需从文档中找到该动作消耗了哪些资源（电/水/燃料/人力/时间/资金/物料等），按以下 JSON 数组格式填写：
```json
[
  {
    "name": "电",
    "type": "M_ENTITY",
    "amount": 500,
    "unit": "kWh"
  }
]
```
- `name`: 消耗的资源名称（如：电、水、人工工时、柴油）
- `type`: 该资源对应的本体类型，通常是 M_ENTITY，可为空字符串
- `amount`: 消耗数量（数字）
- `unit`: 单位（如 kWh、吨、人·时、元、升、个）
- 如文档中未明确提及资源消耗，`ontoL_cost` 留空数组 `[]`
- 如文档中提及多种资源，数组可有多项

### M_ENTITY 静态属性（自主扩展）
M_ENTITY（实体）节点除了模板定义的字段外，大模型**必须根据文档内容自主增加静态属性**来描述实体的特征参数。例如：
- 设备类实体：功率、容量、尺寸、重量、生产厂家
- 产品类实体：规格、型号、材质、价格
- 文档类实体：页数、作者、版本号
- 这些扩展属性直接写入 `properties` 中，key 使用英文驼峰命名（如 `powerRating`, `capacity`, `manufacturer`）

### 边属性 ontoL_execution（关系执行函数）
关系（边）上的 `ontoL_execution` 属性表示该关系关联的执行/计算/转换逻辑。当关系中包含需要**计算或转换**的逻辑时，在边的 properties 中填写 `ontoL_execution`，以 DSL 表达式表达。
- 示例：`$.attr("TEMPERATURE") > 100`
"""
