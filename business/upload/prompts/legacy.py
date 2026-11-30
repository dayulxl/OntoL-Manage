"""
遗留提示词 — 旧版全本体类型提示词 / 分类 / 字段提取 / 关系拼接
============================================================
保留供旧接口（parser.py 的 _run_parse_pipeline、validation.py 等）兼容使用。
新 Step 1~4 不应再调用这些函数。
"""

from business.ontology import load_ontology_types, get_inherited_fields
from .common import fmt_field


# ═══════════════════════════════════════════════════════════════
# build_ontology_prompt — 全量本体类型定义提示词
# ═══════════════════════════════════════════════════════════════

_SEMANTIC_SPEC = """# 语义规范

## 前缀约定（共 9 种编码前缀）

> 所有本体语义体系中的编码前缀，用于区分不同作用域的属性和关系类型。

| 序号 | 作用域 | 名称 | 编码前缀 | 格式示例 | 备注 |
|------|--------|------|----------|----------|------|
| 1 | 对象属性 / 程序属性 | OntoL_languages_dsl 图推理链式语言 | (无前缀，默认语言) | `$n(Person).filter([age>18]).attr(name)` | 系统默认链式查询语言，jQuery 风格，实时查 Memgraph 不走缓存 |
| 2 | 对象属性 | RDFS 语言 | `rdfs:` | `rdfs:subClassOf` | 也支持 RDFS 核心常量，不写前缀 |
| 3 | 对象属性 | OWL2 DL 语言 | `owl2:` | `owl2:equivalentClass` | OWL2 DL 语言为主 |
| 4 | 对象属性 | SWRL 语言 | `swrl:` | `swrl:Entity(?x) ^ hasProp(?x,?v) -> Result(?x)` | SWRL 语法 |
| 5 | 对象属性 | SHACL 语言 | `sh:` | `sh:minCount 1` | SHACL 语法 |
| 6 | 对象属性 | 规则设定 | `rule:` | `rule:forwardChain` / `rule:backwardChain` | 默认前链推理 |
| 7 | 对象属性 | 自定义动态函数 | `func:` | `{"id":"图ID","execution":"函数名"}` | 不对接大模型，用 JSON 调用函数实现 |
| 8 | 图数据操作 | Cypher 查询语言 | `cypher:` | `cypher: MATCH (n:Person {name: 'Alice'}) RETURN n` | Memgraph 原生支持 openCypher 标准 |

## 边属性规范（Memgraph Key-Value，仅标量类型）

| 字段 | 类型 | 必填 | 说明 |
|------|------|:--:|------|

| `ontoL_validationType` | string | | 规则级别 |
| `ontoL_condition` | string | | 边的门控条件 DSL |
| `ontoL_execution` | string | | 边的执行效果 DSL |
| `ontoL_description` | string | | 边的作用说明 |

**边属性示例**：
```

ontoL_validationType: "Strong"
ontoL_condition: "$.attr(\"phone\").contains(\"123\")"
ontoL_description: "校验电话号码格式是否符合规范"
```

> ⚠️ **核心约束**：Memgraph 边属性仅支持标量类型。

## 关系 type — 必须是 10 种固定类型之一
- **基础结构(BS)**: R_CONTAINS, R_TRIGGERS, R_GOVERNS, R_RAISES, R_INSTANTIATES
- **技术耦合(TC)**: R_CALLS, R_DEPENDS_ON
- **动作影响(AI)**: R_GENERATES, R_PRODUCES, R_VERIFIED_BY

## 节点关键属性

### ontoL_precondition（前置条件函数）
节点属性 `ontoL_precondition` 表示触发该节点**之前**必须满足的前置校验条件，以 **OntoL_languages_dsl 链式语言**为主：
- 格式: `$n(TargetEntity).filter([temperature<=100]).attr(*)` — 空返回=条件不满足=阻断
- 或用当前节点简单表达式: `$.attr(temperature) > 100` / `hasProperty:email`

### ontoL_cost（资源消耗）
**M_BEHAVIOR** 的 `ontoL_cost` 属性: JSON 数组 `[{"name":"资源名","type":"M_ENTITY","amount":数字,"unit":"单位"}]`

### 边属性 ontoL_execution（执行函数）
关系上的 `ontoL_execution` 用 OntoL_languages_dsl 链式语法描述图操作逻辑。

## 输出格式（严格 JSON）
只输出以下 JSON，不得包含任何解释文字：

```json
{
  "entities": [
    {
      "name": "实体名称",
      "ont_type": "M_ENTITY",
      "type_name": "实体",
      "properties": {
"""

_OUTPUT_RULES = """      }
    }
  ],
  "relationships": [
    {
      "type": "关系类型(如 R_CONTAINS)",
      "start_node_id": "起始节点名称",
      "end_node_id": "目标节点名称",
      "properties": {
        "note": "Memgraph 属性图模型支持在关系上挂载属性，按需填写"
      }
    }
  ]
}
```

## 重要规则
1. 每个实体必须归类到一个 ont_type（从上面定义的本体类型中选择）
2. 关系 type 必须从 10 种 R_* 固定类型中选择（所有边统一参与推理）
3. 行为节点必须填写 `ontoL_precondition` 和 `ontoL_cost`
4. 只输出 JSON，不要输出任何解释
"""


def build_ontology_prompt() -> str:
    """构建包含所有本体类型定义的完整 LLM 提示词（含语义规范）。"""
    types = load_ontology_types()
    non_root = {tid: td for tid, td in types.items() if tid != "M_ROOT"}

    lines = []
    lines.append("你是一个本体建模专家。请解析文本，识别实体并归类到以下本体类型，填写所有字段。\n")

    # M_ROOT 概览
    root_inherited = get_inherited_fields("M_ROOT") if "M_ROOT" in types else {}
    if root_inherited:
        lines.append(f"# M_ROOT 本体根节点 — {len(root_inherited)} 个基础字段（所有类型继承）\n")
        for f in sorted(root_inherited.values(), key=lambda x: x.get("code", "")):
            lines.append(fmt_field(f))
        lines.append("")

    # 各本体类型 + 完整继承字段
    lines.append("# 本体类型定义\n")
    for tid, tdef in non_root.items():
        lines.append(f"## {tdef.get('name','')} (ont_type={tid}, 类型代码={tdef.get('type_code','')})")
        lines.append(f"描述: {tdef.get('desc','')}")
        all_fields = get_inherited_fields(tid)
        own_fields = [f for f in all_fields.values() if f.get("source_model") == tid]
        inherited_from = [f for f in all_fields.values() if f.get("source_model") != tid]
        lines.append(f"完整字段 ({len(all_fields)} 个归属, {len(inherited_from)} 个继承 + {len(own_fields)} 个归属):")
        for f in sorted(all_fields.values(), key=lambda x: (x.get("source_model", "") == tid, x.get("order", 0), x.get("code", ""))):
            src_tag = "" if f.get("source_model") == tid else f" [继承自 {f.get('source_name','')}]"
            lines.append(fmt_field(f) + src_tag)
        lines.append("")

    # 字段汇总表
    lines.append("# 字段汇总\n")
    lines.append("每个实体需填写的字段 = 该本体类型的完整继承字段列表（含 M_ROOT 基础字段）。\n")
    for tid, tdef in non_root.items():
        all_fields = get_inherited_fields(tid)
        codes = [f.get("code", "") for f in sorted(all_fields.values(), key=lambda x: x.get("code", ""))]
        lines.append(f"{tdef['name']} ({tid}, 共{len(codes)}字段): {', '.join(codes)}")
    lines.append("")

    # 语义规范
    lines.append(_SEMANTIC_SPEC)
    lines.append(_OUTPUT_RULES)
    return "\n".join(lines)


def build_classify_prompt() -> str:
    """构建分类提示词 — 仅让 LLM 判断实体归类，不涉及字段细节。"""
    types = load_ontology_types()
    non_root = [(tid, td) for tid, td in types.items() if tid != "M_ROOT"]

    lines = [
        "你是一个本体建模专家。请解析文本，识别实体并归类到以下本体类型。",
        "只需返回实体名称和本体类型，不需要填写属性字段。",
        "",
        "# 三层体系",
        "",
        "| 层 | 存储位置 | 定位 | 示例 |",
        "|----|----------|------|------|",
        "| 系统本体 | SQLite ontol_model | 固定的本体标准语言 | M_ENTITY(实体), M_BEHAVIOR(行为)… |",
        "| 业务实体分类 | SQLite ontol_domain_model | 业务实例分类模板 | 火力发电厂、变电站… |",
        "| 具体实体 | Memgraph 图节点 | 实际业务对象 | 华能XX火电厂、220kV XX变电站… |",
        "",
        "- `ont_type`：从枚举表中选择，如 M_ENTITY",
        '- `domain_type`：业务分类名，不能跟 ont_type 一样',
        '- `domain_code`：业务编码，优先用国标（GB/T xxx）',
        "",
        "# 本体类型枚举\n",
    ]
    for tid, tdef in non_root:
        lines.append(f"- **{tdef.get('name','')}** (ont_type={tid}, type_code={tdef.get('type_code','')}): {tdef.get('desc','')}")

    lines.append("""
# 本体拆解规范（级联顺序，每实体独立一套）
实体(M_ENTITY) → 场景(M_SCENE) → 行为对象(M_ACTOR) → 数据质量(M_QUALITY) → 规则(M_RULE) → 行为(M_BEHAVIOR) → 实体(M_ENTITY)
异常(M_EXCEPTION)贯穿整个流程。
⚠️ 每个 M_ENTITY 独立一套链。推理机调用 DSL 拿结果 → 根据结果修改状态或跳过。

# 输出格式（严格 JSON，只输出此 JSON）
```json
{
  "entities": [
    {"name": "实体名称", "ont_type": "M_ENTITY", "domain_type": "火力发电厂", "domain_code": "GB/T_4754-4411"}
  ],
  "relationships": [
    {"type": "R_CONTAINS", "start_node_id": "起始实体名", "end_node_id": "目标实体名"}
  ]
}
```""")
    return "\n".join(lines)


def build_extract_prompt(ont_type: str, fields: dict = None) -> str:
    """构建字段提取提示词 — 针对单个本体类型，用继承字段完整列表。"""
    t = load_ontology_types().get(ont_type, {})
    if fields is None:
        fields = get_inherited_fields(ont_type)
    type_name = t.get("name", ont_type)
    type_code = t.get("type_code", "")

    lines = [
        f"你是本体建模专家。请为以下实体提取字段值，该实体类型为 **{type_name}** (ont_type={ont_type}, type_code={type_code})。",
        f"\n# 需填写的字段（共 {len(fields)} 个，含继承字段）\n",
    ]
    for f in sorted(fields.values(), key=lambda x: (x.get("source_model", "") == ont_type, x.get("order", 0), x.get("code", ""))):
        src = f" [继承自 {f.get('source_name', '上级')}]" if f.get("source_model") != ont_type else ""
        lines.append(fmt_field(f) + src)

    lines.append("""
# 级联链上下文（每实体独立一套）
所有实体按级联链组织：M_ENTITY → M_SCENE → M_ACTOR → M_QUALITY → M_RULE → M_BEHAVIOR → M_ENTITY（闭环）
M_EXCEPTION + R_RAISES 贯穿全程。每实体独立一套链，链内可扩展。
推理机调用 DSL 拿结果 → 根据结果修改状态或跳过。

# 输出格式（严格 JSON，只输出此 JSON）
```json
{
  "entities": [
    {
      "name": "实体名称（与输入一致）",
      "ont_type": \"""" + ont_type + """\",
      "properties": {
        "field_code": "从原文提取的值，无法提取则留空"
      }
    }
  ]
}
```

## 规则
1. 每个字段尽量从原文推断，无法提取留空字符串 ""
2. 字段值保持原文语义，不要臆造
3. 置信度字段默认填 "80%"
4. 只输出 JSON，不输出解释
5. **实体(M_ENTITY)**: 必须从原文中自主扩展静态属性
6. **行为(M_BEHAVIOR)**: 必须填写 `ontoL_precondition`（OntoL_languages_dsl 链式语法）和 `ontoL_cost`（JSON数组）
7. **关系边的 properties**: 按需填 ontoL_condition、ontoL_execution、ruleId 等""")
    return "\n".join(lines)


def build_classify_ontology_prompt(m_types: list[dict], r_types: list[dict]) -> str:
    """[DEPRECATED] 旧 Step 1 — 本体要素识别与分类（一次调用出实体+关系）。

    已被 build_entity_classify_prompt + build_relation_extract_prompt 替代。
    保留以兼容可能的外部调用。
    """
    m_lines = []
    for t in m_types:
        code = t.get("code", "")
        name = t.get("name", "")
        desc = t.get("desc", "")
        tc = t.get("type_code", "")
        m_lines.append(f"- **{code}** ({name}, type_code={tc}): {desc}")
    m_enum = "\n".join(m_lines) if m_lines else "- (无可用本体类型)"

    r_lines = []
    for t in r_types:
        code = t.get("code", "")
        name = t.get("name", "")
        desc = t.get("desc", "")
        tc = t.get("type_code", "")
        r_lines.append(f"- **{code}** ({name}, type_code={tc}): {desc}")
    r_enum = "\n".join(r_lines) if r_lines else "- (无可用关系类型)"

    return f"""你是一个本体建模专家。请解析以下文本，识别业务实例和关系，并归类到对应的本体类型中。

# 三层体系
| 层 | 存储位置 | 定位 |
|----|----------|------|
| 系统本体 | SQLite ontol_model | 本体标准语言骨架 |
| 业务分类模板 | SQLite ontol_domain_model | 业务实例抽象分类 |
| **业务实例** | **Memgraph 图节点** | **具体业务对象** |

# 可用本体类型
{m_enum}

# 可用关系类型
{r_enum}

# 级联顺序: 实体→场景→行为主体→数据质量→规则→行为→实体，异常贯穿全程
# 推理机调用 DSL 拿结果 → 根据结果修改数据状态或跳过

# 输出格式（严格 JSON）
```json
{{
  "entities": [
    {{"name": "实体名称", "ont_type": "M_ENTITY", "domain_type": "火力发电厂", "domain_code": "GB/T_4754-4411",
      "properties": {{"ontoL_description": "从原文提取的简要描述"}}}}
  ],
  "relationships": [
    {{"type": "R_CONTAINS", "start_node_id": "起始实体名", "end_node_id": "目标实体名",
      "properties": {{"ontoL_description": "从原文推断的关系说明"}}}}
  ]
}}
```

## 规则
1. ont_type 从上方列表中选择，不可自创
2. 关系 type 从上方列表中选择（R_* 裸值即可，所有边统一参与推理）
3. 每个实体附带 domain_type + domain_code
4. 只输出 JSON，不输出解释"""


def build_relation_prompt(entities_summary: list[dict], r_types: list[dict], r_fields: dict = None) -> str:
    """[DEPRECATED] 旧 Step 4 — 本体关系拼接提示词。

    已由 Step 2 的 build_graph_construction_prompt 替代。
    保留以兼容可能的外部调用。
    """
    entity_lines = []
    for e in entities_summary:
        nm = e.get("name", "?")
        ot = e.get("ont_type", "?")
        dt = e.get("domain_type", "")
        entity_lines.append(f"- {nm} (ont_type={ot}, domain={dt})")
    entity_list = "\n".join(entity_lines)

    r_lines = []
    for t in r_types:
        r_lines.append(f"- **{t.get('code','')}** ({t.get('name','')}): {t.get('desc','')}")
    r_enum = "\n".join(r_lines)

    return f"""你是一个本体建模专家。请为以下实体拼接关系。

# 实体列表
{entity_list}

# 可用关系类型
{r_enum}

# 级联链（每实体独立一套）: 实体→场景→行为主体→数据质量→规则→行为→实体，异常贯穿
# ⚠️ N 个 M_ENTITY → N 套独立链路。推理机: 调用 DSL 拿结果 → 根据结果修改状态或跳过

# 输出格式（严格 JSON）
```json
{{"relationships": [
  {{"type": "R_CONTAINS", "start_node_id": "实体A", "end_node_id": "场景B",
    "properties": {{"ontoL_description": "实体A存在于场景B中"}}}}
]}}
```
只输出 JSON，不输出解释。"""
