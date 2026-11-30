"""本体类型加载器 — 从 SQLite ontol_model / ontol_model_attr / ontol_domain_attr 加载类型定义和继承链。

所有 SQL 通过 infrastructure/db/ontology_repo 执行，本层只做数据变换和缓存。
"""
import re as _re
from pathlib import Path

from common.contracts.domain_parent_relation import validate_domain_parent_relation_type
from typing import Optional

from config.settings import get_db_path
from infrastructure.db.ontology_repo import load_all_model_types, load_all_model_attrs

_ONTOLOGY_TYPES_CACHE: Optional[dict] = None

# 关系类型 code → 中文名映射缓存（如 "R_CONTAINS" → "包含/归属"）
_RELATION_NAME_MAP: Optional[dict[str, str]] = None


def load_ontology_types(force_refresh: bool = False) -> dict:
    """从 SQLite 加载所有本体类型及其字段定义（平铺，带缓存）。

    SQL 在 infrastructure/db/ontology_repo，本函数做数据变换：
    list[model_dict] + list[attr_dict] → {model_id: {id, name, parent_id, fields: [...]}}

    缓存策略（force_refresh）：
      - 默认走缓存：LLM 管道（高频循环调用）复用缓存，避免重复读 DB。
      - force_refresh=True：UI 详情页（/ontology-template）需实时数据，绕过缓存直读 DB。
    """
    global _ONTOLOGY_TYPES_CACHE
    if _ONTOLOGY_TYPES_CACHE is not None and not force_refresh:
        return _ONTOLOGY_TYPES_CACHE

    db_path = Path(get_db_path())
    if not db_path.exists():
        _ONTOLOGY_TYPES_CACHE = {}
        return {}

    # 调 repo 取原始数据（SQL 在 infrastructure 层）
    models = load_all_model_types()
    all_attrs = load_all_model_attrs()

    # ↓ 以下全部是纯 Python 数据变换，不涉及 SQL
    # 按 ontol_model_id 分组属性
    attrs_by_model: dict[str, list[dict]] = {}
    for a in all_attrs:
        mid = a["ontol_model_id"]
        attrs_by_model.setdefault(mid, []).append(a)

    types: dict = {}
    for m in models:
        md = dict(m)
        model_attrs = attrs_by_model.get(md["id"], [])
        types[md["id"]] = {
            "id": md["id"],
            "name": md["name"],
            "parent_id": md.get("ontol_parent_id") or None,
            "type_code": md["ontol_data_type"],
            "desc": md["ontol_model_desc"] or "",
            "fields": [
                {
                    "id": a["id"], "name": a["name"], "code": a["code"],
                    "is_system": a.get("attr_is_system", "0"),
                    "data_type": a["attr_data_type"], "length": a["attr_length"],
                    "required": a["attr_required"], "default": a["attr_default_value"],
                    "desc": a["attr_desc"] or "", "order": a["attr_order"],
                    "format": a.get("attr_format", "0"),
                    "check": a.get("check", ""), "check_val": a.get("check_val", ""),
                    "check_msg": a.get("check_msg", ""),
                }
                for a in model_attrs
            ],
        }

    _ONTOLOGY_TYPES_CACHE = types
    return types


def get_inherited_fields(ont_type: str) -> dict[str, dict]:
    """获取指定本体类型的完整字段列表（含继承链 M_ROOT → … → ont_type）。

    子类型字段覆盖父类型同名字段，返回 {field_code: field_info}。
    """
    types = load_ontology_types()
    if not types or ont_type not in types:
        return {}

    fields: dict[str, dict] = {}
    current_id = ont_type
    visited = set()

    while current_id and current_id in types and current_id not in visited:
        visited.add(current_id)
        t = types[current_id]
        for f in t.get("fields", []):
            code = f.get("code", "")
            if code not in fields:
                fields[code] = {**f, "source_model": current_id, "source_name": t.get("name", "")}
        current_id = t.get("parent_id")

    return fields


def get_relation_name_map() -> dict[str, str]:
    """返回关系类型 code → 中文名映射，从 ontol_model 加载，带内存缓存。

    Returns:
        {"R_CONTAINS": "包含/归属", "R_TRIGGERS": "触发/流转", ...}
    """
    global _RELATION_NAME_MAP
    if _RELATION_NAME_MAP is not None:
        return _RELATION_NAME_MAP

    # 从 infrastructure 层取全量模型数据，在业务层做筛选变换
    try:
        models = load_all_model_types()
        _RELATION_NAME_MAP = {}
        for m in models:
            code = m.get("code", "")
            name = m.get("name", "")
            parent = m.get("ontol_parent_id") or ""
            # 关系类型判定：R_ROOT 自身 或 父节点为 R_ROOT
            if parent == "R_ROOT" or code == "R_ROOT":
                if code:
                    _RELATION_NAME_MAP[code] = name
    except Exception:
        _RELATION_NAME_MAP = {}

    return _RELATION_NAME_MAP


def translate_edge_type(raw_rel_type: str) -> str:
    """将 Memgraph 边原生类型转为中文显示名。

    从边类型（如 R_CONTAINS）中提取关系编码，
    查 ontol_model 获取中文名，找不到则原样返回。

    Args:
        raw_rel_type: Memgraph type(r) 返回值，如 "R_CONTAINS"

    Returns:
        "包含/归属" / "触发/流转" 或原始字符串
    """
    name_map = get_relation_name_map()

    # 提取关系编码（如 R_CONTAINS → R_CONTAINS）
    m = _re.search(r'(R_\w+)$', raw_rel_type)
    if m:
        code = m.group(1)
        ch_name = name_map.get(code, "")
        return ch_name if ch_name else code

    # 裸值直接查映射
    ch_name = name_map.get(raw_rel_type, "")
    return ch_name if ch_name else raw_rel_type


def clear_cache() -> None:
    """清除类型缓存（含关系名映射，用于强制刷新）。"""
    global _ONTOLOGY_TYPES_CACHE, _RELATION_NAME_MAP
    _ONTOLOGY_TYPES_CACHE = None
    _RELATION_NAME_MAP = None


# ═══════════════════════════════════════════════════════════════════════════
# 业务领域模板表（ontol_domain_model + ontol_domain_attr 专用表）
# ═══════════════════════════════════════════════════════════════════════════

_DOMAIN_TYPES_CACHE: Optional[dict] = None


def load_domain_types(force_refresh: bool = False) -> dict:
    """从 SQLite 加载所有领域模型及其字段定义（平铺，带缓存）。

    与 load_ontology_types() 结构一致，但数据源为 ontol_domain_model +
    ontol_domain_attr 专用表。

    缓存策略（force_refresh）：
      - 默认走缓存：LLM 管道（get_merged_field_codes 等高频循环）复用缓存。
      - force_refresh=True：UI 详情页（/domain-model）需实时数据，绕过缓存直读 DB。

    Returns:
        {domain_id: {id, name, parent_id, level, desc, fields: [{code, name, ...}]}}
    """
    global _DOMAIN_TYPES_CACHE
    if _DOMAIN_TYPES_CACHE is not None and not force_refresh:
        return _DOMAIN_TYPES_CACHE

    db_path = Path(get_db_path())
    if not db_path.exists():
        _DOMAIN_TYPES_CACHE = {}
        return {}

    from infrastructure.db.ontology_repo import load_all_domain_models, load_all_domain_attrs

    models = load_all_domain_models()
    all_attrs = load_all_domain_attrs()

    # 按 domain_model_id 分组属性
    attrs_by_model: dict[str, list[dict]] = {}
    for a in all_attrs:
        mid = a["domain_model_id"]
        attrs_by_model.setdefault(mid, []).append(a)

    types: dict = {}
    for m in models:
        md = dict(m)
        model_attrs = attrs_by_model.get(md["id"], [])
        types[md["id"]] = {
            "id": md["id"],
            "name": md["name"],
            "parent_id": md.get("domain_parent_id") or None,
            "parent_relation_type": validate_domain_parent_relation_type(
                md.get("domain_parent_relation_type")
            ),
            "level": md.get("domain_level", 0),
            "desc": (md.get("domain_description") or "").strip(),
            "ontol_model_id": md.get("ontol_model_id") or None,  # [FEAT] FK→ontol_model，级联字段查询
            "db_dynamic_source": md.get("db_dynamic_source") or "",
            "version": md.get("version") or 1,
            "fields": [
                {
                    "id": a["id"], "name": a["name"], "code": a["code"],
                    "data_type": a["attr_data_type"], "length": a["attr_length"],
                    "required": a["attr_required"], "default": a["attr_default_value"],
                    "desc": a["attr_desc"] or "", "order": a["attr_order"],
                    "format": a.get("attr_format", "0"),
                    "is_system": a.get("attr_is_system", "0"),
                    "check": a.get("check", ""), "check_val": a.get("check_val", ""),
                    "check_msg": a.get("check_msg", ""),
                }
                for a in model_attrs
            ],
        }

    _DOMAIN_TYPES_CACHE = types
    return types


def get_domain_inherited_fields(domain_id: str) -> dict[str, dict]:
    """获取指定领域模型的完整字段列表（含继承链：沿 domain_parent_id 上溯）。

    下级字段覆盖上级同 code 字段，返回 {field_code: field_info}。
    上溯顺序：从当前节点 → 逐级父节点 → 根节点，先用先赢（child wins）。
    """
    types = load_domain_types()
    if not types or domain_id not in types:
        return {}

    fields: dict[str, dict] = {}
    current_id = domain_id
    visited: set[str] = set()

    while current_id and current_id in types and current_id not in visited:
        visited.add(current_id)
        t = types[current_id]
        for f in t.get("fields", []):
            code = f.get("code", "")
            if code not in fields:
                fields[code] = {**f, "source_model": current_id, "source_name": t.get("name", "")}
        current_id = (
            t.get("parent_id")
            if t.get("parent_relation_type") == "R_SUBCLASS_OF"
            else None
        )

    return fields


# ── 特征本体类型缓存 ──
_FEATURE_TYPES_CACHE: dict | None = None


def load_feature_types() -> dict:
    """从 SQLite 加载所有特征本体模型及其字段定义（平铺，带缓存）。

    数据源为 ontol_feature_model + ontol_feature_attr 专用表。

    Returns:
        {feature_id: {id, name, parent_id, level, desc, fields: [{code, name, ...}]}}
    """
    global _FEATURE_TYPES_CACHE
    if _FEATURE_TYPES_CACHE is not None:
        return _FEATURE_TYPES_CACHE

    db_path = Path(get_db_path())
    if not db_path.exists():
        _FEATURE_TYPES_CACHE = {}
        return {}

    from infrastructure.db.ontology_repo import load_all_feature_models, load_all_feature_attrs

    models = load_all_feature_models()
    all_attrs = load_all_feature_attrs()

    attrs_by_model: dict[str, list[dict]] = {}
    for n in all_attrs:
        mid = n["feature_model_id"]
        attrs_by_model.setdefault(mid, []).append(n)

    types: dict = {}
    for m in models:
        md = dict(m)
        model_attrs = attrs_by_model.get(md["id"], [])
        types[md["id"]] = {
            "id": md["id"],
            "name": md["name"],
            "parent_id": md.get("feature_parent_id") or None,
            "level": md.get("feature_level", 0),
            "desc": (md.get("feature_description") or "").strip(),
            "ontol_domain_model_id": md.get("ontol_domain_model_id") or None,
            "ontol_model_id": md.get("ontol_model_id") or None,
            "fields": [
                {"id": a["id"], "name": a["name"], "code": a["code"],
                 "order": a.get("order", 0), "ontol_model_id": a.get("ontol_model_id"),
                 "data_type": a.get("attr_data_type", ""), "length": a.get("attr_length", ""),
                 "required": a.get("attr_required", "0"), "default": a.get("attr_default_value", ""),
                 "desc": a.get("attr_desc", ""), "format": a.get("attr_format", "0"),
                 "is_system": a.get("attr_is_system", "0"),
                 "check": a.get("check", ""), "check_val": a.get("check_val", ""),
                 "check_msg": a.get("check_msg", "")}
                for a in model_attrs
            ],
        }

    _FEATURE_TYPES_CACHE = types
    return types


def get_feature_inherited_fields(feature_id: str) -> dict[str, dict]:
    """获取指定特征本体模型的完整字段列表（含继承链：沿 feature_parent_id 上溯）。

    下级字段覆盖上级同 code 字段，返回 {field_code: field_info}。
    """
    types = load_feature_types()
    if not types or feature_id not in types:
        return {}

    fields: dict[str, dict] = {}
    current_id = feature_id
    visited: set[str] = set()

    while current_id and current_id in types and current_id not in visited:
        visited.add(current_id)
        t = types[current_id]
        for f in t.get("fields", []):
            code = f.get("code", "")
            if code not in fields:
                fields[code] = {**f, "source_model": current_id, "source_name": t.get("name", "")}
        current_id = t.get("parent_id")

    return fields


def clear_feature_cache() -> None:
    """清除特征本体模型缓存。"""
    global _FEATURE_TYPES_CACHE
    _FEATURE_TYPES_CACHE = None


def clear_domain_cache() -> None:
    """清除领域模型缓存（同时清除 feature 缓存）。"""
    global _DOMAIN_TYPES_CACHE, _FEATURE_TYPES_CACHE
    _DOMAIN_TYPES_CACHE = None
    _FEATURE_TYPES_CACHE = None


# ═══════════════════════════════════════════════════════════════
# ChromaDB 本体知识库索引（向量检索 → Memgraph 图推理）
# ═══════════════════════════════════════════════════════════════

from business.ontology.onto_index_service import (
    syncNode,
    deleteNode,
    indexNode,
    indexNodes,
    rebuildIndex,
    searchOntology,
)
