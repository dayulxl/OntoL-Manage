"""
业务领域模板 通用接口层
=====================
ontol_domain_model 表的通用 CRUD，供后端其他模块通过 Python import 直接调用。

使用方式:
    from business.domain_model import list_domains, get_domain, create_domain
"""

from business.domain_model.domain_service import (
    # ontol_domain_model CRUD
    list_domains,
    get_domain,
    get_domain_by_code,
    search_domains,
    search_domains_full,
    count_domains,
    create_domain,
    update_domain,
    delete_domain,
    upsert_domain,
    # ontol_domain_attr 字段 CRUD
    list_domain_fields,
    get_domain_field,
    create_domain_field,
    update_domain_field,
    delete_domain_field,
    list_domain_field_codes,
    # 继承链 + 树
    get_domain_with_fields,
    get_domain_inherited_field_codes,
    build_domain_tree,
)

# ── 图数据校验与写入（给大模型用的安全写入接口）──
from business.domain_model.graph_validate import (
    validate_field_value,
    validate_props,
    validate_and_update_node,
    validate_and_merge_node,
    validate_and_update_node_by_name,
    get_field_templates,
    batch_create_entities,
)
