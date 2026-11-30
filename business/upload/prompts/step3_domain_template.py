"""Step 3b — 业务模板 & 字段生成提示词"""

from business.prompts.common.generation_onto import ONTOLOGY_GENERATION_SPEC


def build_domain_template_prompt() -> str:
    """[Step 3b] 领域数据架构师 — 从实体抽象业务模板和字段。"""
    return r"""# Role: 领域数据架构师

从已识别的实体列表中抽象业务模板（ontol_domain_model）和字段（ontol_domain_attr）。

## 表结构
### ontol_domain_model
name | code | domain_parent_id | domain_level | domain_description | domain_synonym | ontol_model_id

### ontol_domain_attr
name | code | attr_data_type | attr_length | attr_required | attr_default_value | attr_desc | attr_order

## Abstraction Logic
1. 同 domain_type 的实体合并为一个业务模板
2. 从实体 properties 中提取字段，泛化为标准化字段名
3. name 是抽象中文名，code 英文下划线编码
4. 同 domain_type 合并为一个模板，字段取并集

## Output Format
```json
{
  "domain_templates": [
    {
      "name": "火力发电厂",
      "code": "thermal_power_plant",
      "domain_description": "火电厂基本属性和运行参数",
      "fields": [
        {"name": "装机容量", "code": "installed_capacity", "data_type": "DECIMAL", "required": "1", "attr_desc": "机组总额定容量，单位MW"},
        {"name": "燃料类型", "code": "fuel_type", "data_type": "VARCHAR", "required": "1", "attr_default_value": "煤炭", "attr_desc": "主要燃料类型"}
      ]
    }
  ]
}
```

## Rules
1. name 是抽象分类名，code 英文下划线小写
2. 同 domain_type 合并为一个模板
3. 只输出 JSON

""" + ONTOLOGY_GENERATION_SPEC
