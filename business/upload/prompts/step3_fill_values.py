"""
Step 3 — 属性值填写提示词
========================
按 ont_type + 字段模板 → LLM 推断填写每个字段的值。
符号语言只用 OntoL_languages_dsl（系统自研 DSL），不引入其他前缀语言。
"""

from business.ontology import load_ontology_types
from business.prompts.common.generation_onto import ONTOLOGY_GENERATION_SPEC
from business.prompts.common.dsl import ONTOLOGY_DSL_SPEC


def build_fill_values_prompt(ont_type: str, fields: dict) -> str:
    """[Step 3] 对已有字段模板填写合理的值。

    Args:
        ont_type: 本体类型 code
        fields: 字段模板 dict {code: {name, data_type, required, default, desc, ...}}
    """
    t = load_ontology_types().get(ont_type, {})
    type_name = t.get("name", ont_type)

    sorted_items = sorted(
        fields.items(),
        key=lambda x: (
            x[1].get("required", "0") != "1",
            x[1].get("order", 0),
            x[0],
        )
    )

    field_lines: list[str] = []
    for code, f in sorted_items:
        req = "必填" if f.get("required", "0") == "1" else "可选"
        dtype = f.get("data_type", "VARCHAR")
        desc = f.get("desc", "")
        default = f.get("default", "")
        name = f.get("name", code)
        src = f" [继承自 {f.get('source_name', '上级')}]" if f.get("source_model") != ont_type else ""
        field_lines.append(
            f"  - {code} ({name}): {req}, {dtype}, "
            f"默认={default or '—'}, 描述={desc or '—'}{src}"
        )

    # 按本体类型生成专属填写指引
    type_specific_rules: list[str] = []
    if ont_type == "M_BEHAVIOR":
        type_specific_rules = [
            "6. **本类型为行为(M_BEHAVIOR)**: "
            "`ontoL_precondition` 字段必须用 OntoL_languages_dsl 写前置校验条件，**只能写一行**，不要换行、不要加 `.execute()`。"
            "格式: `$n(目标标签).filter([条件]).attr(*)`，"
            "空返回=条件不满足=阻断。如 `$n(Sensor).filter([temperature>100]).attr(*)`",
            "7. `ontoL_cost` 字段必须从原文中识别消耗的资源，按 JSON 数组填写: "
            "[{\"name\":\"资源名\",\"type\":\"M_ENTITY\",\"amount\":数字,\"unit\":\"单位\"}]。"
            "如原文未提及则填 []",
        ]
    elif ont_type == "M_ENTITY":
        type_specific_rules = [
            "6. **本类型为实体(M_ENTITY)**: 除了模板字段，必须从原文中自主扩展静态属性"
            "（功率/容量/规格/型号/尺寸/重量等），key 用英文驼峰命名",
        ]
    elif ont_type == "M_RULE":
        type_specific_rules = [
            "6. **本类型为规则(M_RULE)**: `ontoL_precondition` 字段用 OntoL_languages_dsl 链式语言描述规则触发的前置条件，"
            "不要加 `.execute()`。格式: `$n(目标标签).filter([条件]).attr(*)`",
        ]

    type_specific_section = "\n".join(type_specific_rules) if type_specific_rules else ""

    return f"""你是本体建模专家。请为类型 **{type_name}** (ont_type={ont_type}) 的每个字段填写合理的值。

# 字段模板（共 {len(fields)} 个字段）
{chr(10).join(field_lines)}

# 填写规则
1. 有默认值的字段填默认值；必填且无默认值的根据字段名+描述推断合理值
2. `ontoL_precondition` / `func` 用 OntoL_languages_dsl 链式语法，**必须写成一行简单表达式**：
   - 只能有一条链，不能写复杂逻辑（禁止条件分支/循环/多步操作）
   - 不要换行、不要代码块、不要加 `.execute()`（推理机自动执行）
   - 常用方法: `$n()`, `$()`, `.filter()`, `.not_()`, `.attr()`, `.next_n()`, `.next_n(*)`, `.count()`, `.limit()`, `.order_by()`, `.sum()`, `.avg()`
   - 简单表达式: `$.attr(key) > N` / `hasProperty:key`（需要当前节点上下文）
   - 如果需要复杂逻辑才能表达 → 说明当前本体粒度太粗，应该拆分成更细的本体，不要硬写复杂表达式
3. 数值字段填合理数值（confidence填0.80, priority填0）
4. 描述类字段填一段简短说明；标识类字段填英文驼峰或下划线小写
5. 只输出 JSON，不输出解释
{type_specific_section}

# 输出格式（严格 JSON）
```json
{{
  "entities": [
    {{
      "name": "实体名称（与输入一致）",
      "properties": {{
        "field_code": "填写的值"
      }}
    }}
  ]
}}
```

""" + ONTOLOGY_DSL_SPEC + ONTOLOGY_GENERATION_SPEC
