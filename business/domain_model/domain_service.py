"""
业务领域模板 通用 CRUD 服务层
============================
为 ontol_domain_model 表提供内部模块调用的通用接口。

所有 SQL 通过 BaseRepository 执行，本层只做数据变换。
返回 Python dict/list，不抛 HTTPException。

使用方式:
    from business.domain_model import list_domains, get_domain, create_domain
"""

import asyncio
from typing import Optional

from business.tool.dateUtils import DateUtils
from common.contracts.domain_parent_relation import validate_domain_parent_relation_type
from business.tool.uuid_gen import new_id
from business.dynamic_constant.attr_data_type_const import DATA_TYPE_DEFAULT
from business.ontology.system_fields import mirror_template_fields
from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver

_domain_repo = BaseRepository(get_driver(), "ontol_domain_model", pk="id", soft_delete=True)
# 领域字段专用表 ontol_domain_attr（不再复用 ontol_model_attr + attr_mapping 过滤）
_attr_repo = BaseRepository(get_driver(), "ontol_domain_attr", pk="id", soft_delete=True)
_ontology_generation_lock = asyncio.Lock()


# ═══════════════════════════════════════════════════════════════════════════
# 查询 — ontol_domain_model 表
# ═══════════════════════════════════════════════════════════════════════════

def list_domains(
    *, where: Optional[dict] = None,
    order_by: str = "domain_level, id", limit: int = 500, offset: int = 0,
) -> list[dict]:
    return _domain_repo.list_rows_sync(where=where, order_by=order_by, limit=limit, offset=offset)


def get_domain(domain_id: str) -> Optional[dict]:
    return _domain_repo.get_by_id_sync(domain_id)


def get_domain_by_code(code: str) -> Optional[dict]:
    rows = _domain_repo.list_rows_sync(where={"code": code}, limit=1)
    return rows[0] if rows else None


def search_domains(keyword: str, *, columns: Optional[list[str]] = None, limit: int = 200) -> list[dict]:
    if columns is None:
        columns = ["name", "code", "domain_description", "domain_synonym"]
    like_clauses = [f"{c} LIKE ?" for c in columns]
    pattern = f"%{keyword}%"
    return _domain_repo.execute_raw_sync(
        f"SELECT * FROM ontol_domain_model WHERE delete_flag='0'"
        f" AND ({' OR '.join(like_clauses)}) ORDER BY domain_level, id LIMIT ?",
        *([pattern] * len(columns)), limit,
    )


def count_domains(where: Optional[dict] = None) -> int:
    return _domain_repo.count_sync(where=where)


def search_domains_full(
    keywords: list[str],
    *,
    search_columns: Optional[list[str]] = None,
    limit: int = 200,
) -> list[dict]:
    """按多个关键词模糊搜索业务领域模板，含全部表字段 + 下游字段列表。

    每个关键词在 name / domain_synonym / query_variant 三列中模糊匹配（OR），
    多个关键词之间也是 OR 关系（任意关键词命中即返回）。

    Args:
        keywords: 搜索关键词列表，如 ["火力发电", "风电"]
        search_columns: 在哪些列中搜索，默认 name + domain_synonym + query_variant
        limit: 最大返回条数

    Returns:
        [{
            ...全部 ontol_domain_model 表字段,
            "fields": [{...ontol_domain_attr 表字段}, ...]  # 该模板的下游字段
        }, ...]
    """
    if not keywords:
        return []
    if search_columns is None:
        search_columns = ["name", "domain_synonym", "query_variant"]

    # 构建 SQL: 每个关键词 → (col1 LIKE ? OR col2 LIKE ? OR col3 LIKE ?)，关键词之间 OR
    group_clauses = []
    params = []
    for kw in keywords:
        group = "(" + " OR ".join(f"{c} LIKE ?" for c in search_columns) + ")"
        group_clauses.append(group)
        params.extend([f"%{kw}%"] * len(search_columns))

    sql = (
        f"SELECT * FROM ontol_domain_model WHERE delete_flag='0'"
        f" AND ({' OR '.join(group_clauses)}) ORDER BY domain_level, id LIMIT ?"
    )
    params.append(limit)
    domains = _domain_repo.execute_raw_sync(sql, *params)

    if not domains:
        return []

    # 批量查出所有匹配 domain 的字段
    domain_ids = [d["id"] for d in domains]
    placeholders = ",".join("?" * len(domain_ids))
    all_fields = _attr_repo.execute_raw_sync(
        f"SELECT * FROM ontol_domain_attr WHERE domain_model_id IN ({placeholders})"
        f" AND delete_flag='0' ORDER BY attr_is_system DESC, attr_order, code",
        *domain_ids,
    )

    # 按 domain_model_id 分组
    fields_by_domain: dict[str, list[dict]] = {did: [] for did in domain_ids}
    for f in all_fields:
        fields_by_domain.setdefault(f["domain_model_id"], []).append(f)

    # 组装结果
    result = []
    for d in domains:
        item = dict(d)
        item["fields"] = fields_by_domain.get(d["id"], [])
        result.append(item)

    return result


# ═══════════════════════════════════════════════════════════════════════════
# 写入 — ontol_domain_model 表
# ═══════════════════════════════════════════════════════════════════════════

def _clear_cache():
    from business.ontology import clear_domain_cache
    clear_domain_cache()


def _bump_domain_version(domain_id: str) -> None:
    """记录资产内容变更，供原始图增量生成判断对应版本。"""
    get_driver().execute_sync(
        "UPDATE ontol_domain_model SET version=COALESCE(version, 0) + 1 "
        "WHERE id=? AND delete_flag='0'",
        (domain_id,),
    )


def _require_domain(domain_id: str) -> dict:
    domain = get_domain(domain_id)
    if domain is None:
        raise ValueError(f"领域模板不存在: {domain_id}")
    return domain


def _require_entity_domain(domain_id: str) -> dict:
    domain = _require_domain(domain_id)
    if domain.get("ontol_model_id") != "M_ENTITY":
        raise ValueError("领域模板必须使用实体本体类型")
    return domain


def _validate_domain_parent(domain_id: str, parent_id: Optional[str]) -> None:
    """确保业务实体树只引用有效实体，并且不形成父子环。"""
    parent_id = (parent_id or "").strip()
    if not parent_id:
        return
    if parent_id == domain_id:
        raise ValueError("业务实体不能挂载到自身")

    visited = {domain_id}
    cursor = _require_entity_domain(parent_id)
    while cursor.get("domain_parent_id"):
        cursor_id = cursor["id"]
        if cursor_id in visited:
            raise ValueError("业务实体不能形成循环父子关系")
        visited.add(cursor_id)
        cursor = _require_entity_domain((cursor.get("domain_parent_id") or "").strip())


def _normalize_domain_field_data(data: dict) -> dict:
    """兼容字段 API 的简写参数和页面使用的数据库列名参数。"""
    normalized = dict(data)
    aliases = {
        "attr_data_type": "data_type",
        "attr_length": "length",
        "attr_digit": "digit",
        "attr_is_only": "is_only",
        "attr_cascade_colum": "cascade_colum",
        "attr_data_source_flag": "data_source_flag",
        "attr_data_source": "data_source",
        "attr_required": "required",
        "attr_default_value": "default",
        "attr_order": "order",
        "attr_desc": "desc",
        "attr_format": "format",
    }
    for source, target in aliases.items():
        if source in normalized and target not in normalized:
            normalized[target] = normalized[source]
    return normalized


def create_domain(data: dict) -> str:
    if not data.get("name") or not data.get("code"):
        raise ValueError("name 和 code 为必填字段")
    ontol_model_id = data.get("ontol_model_id") or "M_ENTITY"
    if ontol_model_id != "M_ENTITY":
        raise ValueError("业务实体必须使用实体本体类型；非实体本体请创建为特征本体")
    rid = data.get("id") or new_id()
    _validate_domain_parent(rid, data.get("domain_parent_id"))
    parent_relation_type = validate_domain_parent_relation_type(
        data.get("domain_parent_relation_type")
    )
    _domain_repo.insert_sync({
        "id": rid, "name": data["name"], "code": data["code"],
        "domain_parent_id": data.get("domain_parent_id"),
        "domain_parent_relation_type": parent_relation_type,
        "domain_level": data.get("domain_level", 0),
        "domain_description": data.get("domain_description", ""),
        "domain_synonym": data.get("domain_synonym", ""),
        "query_variant": data.get("query_variant", ""),
        "ontol_model_id": ontol_model_id,
        "db_dynamic_source": data.get("db_dynamic_source", ""),
        "version": 1,
        "create_user": data.get("create_user", ""),
        "update_user": data.get("update_user", ""),
    })
    # 补本体模板的预设字段（attr_is_system='1'）
    if ontol_model_id:
        sync_preset_fields_from_ontology(rid, ontol_model_id, data.get("preset_defaults"))
    _clear_cache()
    return rid


def sync_preset_fields_from_ontology(domain_id: str, ontol_model_id: str, default_overrides: Optional[dict] = None) -> int:
    """把本体模板的继承字段补到领域模型的预设字段（attr_is_system='1'）。

    Args:
        domain_id: 领域模板 ID
        ontol_model_id: 本体模板 ID（如 M_ENTITY）
        default_overrides: 字段 code → 默认值 覆盖（新建时预览里修改的默认值）

    Returns:
        补入的字段数量
    """
    from business.ontology import get_inherited_fields
    fields = get_inherited_fields(ontol_model_id)
    if not fields:
        return 0
    default_overrides = default_overrides or {}
    existing_codes = list_domain_field_codes(domain_id)
    cnt = 0
    for code, finfo in fields.items():
        if not code.startswith("ontoL_"):
            continue
        if code in existing_codes:
            continue
        _attr_repo.insert_sync({
            "id": new_id(), "domain_model_id": domain_id,
            "name": finfo.get("name") or code, "code": code,
            "attr_data_type": finfo.get("data_type") or DATA_TYPE_DEFAULT,
            "attr_length": finfo.get("length") or "",
            "attr_required": finfo.get("required") or "0",
            "attr_default_value": default_overrides.get(code, finfo.get("default") or ""),
            "attr_is_system": "1", "attr_order": finfo.get("order") or 0,
            "attr_desc": finfo.get("desc") or "",
            "attr_format": finfo.get("format") or "0",
            "create_user": "system",
        })
        cnt += 1
    if cnt:
        _clear_cache()
    return cnt


def update_domain(domain_id: str, data: dict) -> bool:
    if not data:
        raise ValueError("没有要更新的字段")
    _require_domain(domain_id)
    if "name" in data and not str(data["name"] or "").strip():
        raise ValueError("name 不能为空")
    if "ontol_model_id" in data and data["ontol_model_id"] != "M_ENTITY":
        raise ValueError("业务实体必须使用实体本体类型；非实体本体请创建为特征本体")
    if "domain_parent_id" in data:
        if "domain_parent_relation_type" not in data:
            raise ValueError("变更 domain_parent_id 时必须显式提供 domain_parent_relation_type")
        _validate_domain_parent(domain_id, data.get("domain_parent_id"))
    if "domain_parent_relation_type" in data:
        data["domain_parent_relation_type"] = validate_domain_parent_relation_type(
            data.get("domain_parent_relation_type")
        )
    # 切换本体模板：清空旧预设字段，重新继承新模板字段
    resync_preset = bool(data.pop("resync_preset_fields", False))
    skip_keys = {"id", "create_time", "create_user", "delete_flag", "is_system", "version"}
    updates = {k: v for k, v in data.items() if k not in skip_keys}
    _domain_repo.update_sync(domain_id, updates)
    # 切换模板后：物理删除旧预设字段（attr_is_system='1'），再继承新模板字段
    if resync_preset and updates.get("ontol_model_id"):
        get_driver().execute_sync(
            "DELETE FROM ontol_domain_attr WHERE domain_model_id=? AND attr_is_system='1'",
            (domain_id,),
        )
        sync_preset_fields_from_ontology(domain_id, updates["ontol_model_id"])
    _bump_domain_version(domain_id)
    _clear_cache()
    return True


def delete_domain(domain_id: str, *, soft: bool = True) -> bool:
    _require_entity_domain(domain_id)
    children = _domain_repo.list_rows_sync(
        where={"domain_parent_id": domain_id}, limit=1,
    )
    if children:
        raise ValueError("请先迁移或删除下游业务实体")
    from business.domain_model.feature_model import list_features

    if list_features(where={"ontol_domain_model_id": domain_id}, limit=1):
        raise ValueError("请先删除或迁移该实体下的特征本体")
    for field in list_domain_fields(domain_id):
        _attr_repo.delete_sync(field["id"], soft=soft)
    _domain_repo.delete_sync(domain_id, soft=soft)
    _clear_cache()
    return True


def upsert_domain(data: dict, conflict_columns: Optional[list[str]] = None) -> str:
    if conflict_columns is None:
        conflict_columns = ["code"]
    payload = dict(data)
    ontol_model_id = payload.get("ontol_model_id") or "M_ENTITY"
    if ontol_model_id != "M_ENTITY":
        raise ValueError("业务实体必须使用实体本体类型；非实体本体请创建为特征本体")
    payload["ontol_model_id"] = ontol_model_id
    payload["domain_parent_relation_type"] = validate_domain_parent_relation_type(
        payload.get("domain_parent_relation_type")
    )
    if not payload.get("id"):
        payload["id"] = new_id()
    # version 只由服务端维护；已有资产的 upsert 也必须递增一次。
    payload.pop("version", None)
    existing = _domain_repo.list_rows_sync(
        where={col: payload.get(col) for col in conflict_columns},
        limit=1,
        include_deleted=True,
    )
    domain_id = existing[0]["id"] if existing else payload["id"]
    payload["id"] = domain_id
    _validate_domain_parent(
        domain_id,
        payload.get("domain_parent_id") if "domain_parent_id" in payload
        else (existing[0].get("domain_parent_id") if existing else None),
    )
    update_columns = [
        column for column in payload
        if column not in conflict_columns and column != "id"
    ]
    _domain_repo.upsert_sync(payload, conflict_columns, update_columns=update_columns)
    if existing:
        _bump_domain_version(domain_id)
    _clear_cache()
    return domain_id


# ═══════════════════════════════════════════════════════════════════════════
# 字段 CRUD — ontol_domain_attr 专用表
# ═══════════════════════════════════════════════════════════════════════════

def list_domain_fields(domain_id: str, *, is_system: Optional[str] = None) -> list[dict]:
    """查询指定领域模板的字段列表（从 ontol_domain_attr 表）。"""
    conds = ["domain_model_id = ?", "delete_flag = '0'"]
    params = [domain_id]
    if is_system is not None:
        conds.append("attr_is_system = ?")
        params.append(is_system)
    w = " AND ".join(conds)
    return _attr_repo.execute_raw_sync(
        f"SELECT * FROM ontol_domain_attr WHERE {w} ORDER BY attr_is_system DESC, attr_order, code",
        *params,
    )


def get_domain_field(attr_id: str) -> Optional[dict]:
    return _attr_repo.get_by_id_sync(attr_id)


def create_domain_field(domain_id: str, data: dict) -> str:
    """在 ontol_domain_attr 表中创建领域字段。

    Args:
        domain_id: 所属领域模板 ID (写入 domain_model_id 列)
        data: 字段属性字典，至少含 code

    Returns:
        新字段记录的 id
    """
    data = _normalize_domain_field_data(data)
    if not data.get("code"):
        raise ValueError("code 为必填字段")
    if data["code"].startswith("ontoL_"):
        raise ValueError("ontoL_ 前缀保留给系统预设字段")
    _require_domain(domain_id)
    rid = new_id()
    _attr_repo.insert_sync({
        "id": rid, "domain_model_id": domain_id,
        "name": data.get("name", data["code"]), "code": data["code"],
        "attr_data_type": data.get("data_type", DATA_TYPE_DEFAULT),
        "attr_length": data.get("length", ""),
        "attr_digit": data.get("digit", ""),
        "attr_is_only": data.get("is_only", "0"),
        "attr_cascade_colum": data.get("cascade_colum", ""),
        "attr_data_source_flag": data.get("data_source_flag", ""),
        "attr_data_source": data.get("data_source", ""),
        "attr_required": data.get("required", "0"),
        "attr_default_value": data.get("default", ""),
        "attr_is_system": "0", "attr_order": data.get("order", 0),
        "attr_desc": data.get("desc", ""),
        "attr_format": data.get("format", "0"),
        "check": data.get("check", ""),
        "check_val": data.get("check_val", ""),
        "check_msg": data.get("check_msg", ""),
        "create_user": data.get("create_user", ""),
    })
    _bump_domain_version(domain_id)
    _clear_cache()
    return rid


def update_domain_field(attr_id: str, data: dict, *, expected_domain_id: Optional[str] = None) -> bool:
    data = _normalize_domain_field_data(data)
    if expected_domain_id is not None and {"domain_model_id", "ontol_model_id"}.intersection(data):
        raise ValueError("嵌套字段接口不支持变更所属实体")
    field_map = {
        "name": "name", "code": "code", "data_type": "attr_data_type",
        "length": "attr_length", "digit": "attr_digit",
        "required": "attr_required", "is_only": "attr_is_only",
        "cascade_colum": "attr_cascade_colum", "data_source_flag": "attr_data_source_flag",
        "data_source": "attr_data_source", "default": "attr_default_value",
        "desc": "attr_desc", "format": "attr_format", "order": "attr_order",
        "check": "check", "check_val": "check_val", "check_msg": "check_msg",
        # 支持移动字段到其他领域模板（兼容前端旧参数名 ontol_model_id）
        "domain_model_id": "domain_model_id",
        "ontol_model_id": "domain_model_id",
    }
    existing = get_domain_field(attr_id)
    if existing is None:
        raise ValueError(f"字段不存在: {attr_id}")
    if expected_domain_id is not None and existing["domain_model_id"] != expected_domain_id:
        raise ValueError("字段不属于当前领域模板")
    if existing.get("code", "").startswith("ontoL_"):
        # 预设字段（从本体模板继承）仅默认值可修改，其余属性锁定
        if "default" not in data:
            raise PermissionError("系统预设字段仅默认值可修改")
        _attr_repo.update_sync(attr_id, {"attr_default_value": data["default"]})
        _bump_domain_version(existing["domain_model_id"])
        _clear_cache()
        return True
    updates = {}
    for key, col in field_map.items():
        if key in data:
            updates[col] = data[key]
    if not updates:
        raise ValueError("没有可更新的字段")
    moved_domain_id = updates.get("domain_model_id")
    if moved_domain_id and moved_domain_id != existing["domain_model_id"]:
        _require_entity_domain(moved_domain_id)
    _attr_repo.update_sync(attr_id, updates)
    _bump_domain_version(existing["domain_model_id"])
    if moved_domain_id and moved_domain_id != existing["domain_model_id"]:
        _bump_domain_version(moved_domain_id)
    _clear_cache()
    return True


def set_domain_preset_override(domain_id: str, code: str, default_value: str) -> bool:
    """为动态继承的预设字段保存当前领域资产的默认值覆盖。"""
    domain = _require_domain(domain_id)
    from business.ontology import get_inherited_fields

    template_fields = get_inherited_fields(domain.get("ontol_model_id") or "M_ENTITY")
    field = template_fields.get(code)
    if field is None or not code.startswith("ontoL_"):
        raise ValueError("不是当前实体继承的预设字段")

    rows = _attr_repo.execute_raw_sync(
        "SELECT id FROM ontol_domain_attr WHERE domain_model_id=? AND code=? AND delete_flag='0' LIMIT 1",
        domain_id, code,
    )
    if rows:
        _attr_repo.update_sync(rows[0]["id"], {"attr_default_value": default_value})
    else:
        _attr_repo.insert_sync({
            "id": new_id(), "domain_model_id": domain_id,
            "name": field.get("name") or code, "code": code,
            "attr_data_type": field.get("data_type") or DATA_TYPE_DEFAULT,
            "attr_length": field.get("length") or "",
            "attr_required": field.get("required") or "0",
            "attr_default_value": default_value, "attr_is_system": "1",
            "attr_order": field.get("order") or 0,
            "attr_desc": field.get("desc") or "",
            "attr_format": field.get("format") or "0", "create_user": "system",
        })
    if code == "ontoL_db_dynamic_source":
        _domain_repo.update_sync(domain_id, {"db_dynamic_source": default_value})
    _bump_domain_version(domain_id)
    _clear_cache()
    return True


def delete_domain_field(
    attr_id: str, *, soft: bool = True, expected_domain_id: Optional[str] = None,
) -> bool:
    existing = get_domain_field(attr_id)
    if existing is None:
        return False
    if expected_domain_id is not None and existing["domain_model_id"] != expected_domain_id:
        raise ValueError("字段不属于当前领域模板")
    if existing.get("code", "").startswith("ontoL_"):
        raise PermissionError("系统预设字段不可删除")
    _attr_repo.delete_sync(attr_id, soft=soft)
    _bump_domain_version(existing["domain_model_id"])
    _clear_cache()
    return True


def list_domain_field_codes(domain_id: str) -> set[str]:
    """获取指定领域模板的字段 code 集合（从 ontol_domain_attr 表查询）。"""
    rows = _attr_repo.execute_raw_sync(
        "SELECT code FROM ontol_domain_attr WHERE domain_model_id=? AND delete_flag='0'",
        domain_id,
    )
    return {r["code"] for r in rows}


# ═══════════════════════════════════════════════════════════════════════════
# 继承链查询 — 委托 business.ontology 缓存层
# ═══════════════════════════════════════════════════════════════════════════

def get_domain_with_fields(domain_id: str) -> Optional[dict]:
    from business.ontology.template_service import get_domain_fields as _get
    try:
        return _get(domain_id)
    except ValueError:
        return None


def get_domain_inherited_field_codes(domain_ids: list[str]) -> list[dict]:
    from business.ontology.template_service import get_merged_field_codes as _get
    return _get(domain_ids)


def build_domain_tree() -> list[dict]:
    from business.ontology.template_service import build_model_tree
    return build_model_tree(
        table="ontol_domain_model", parent_col="domain_parent_id",
        desc_col="domain_description", attr_mapping="01",
        extra_cols="domain_level AS type_code, domain_synonym AS synonym, query_variant, ontol_model_id, db_dynamic_source, domain_parent_relation_type",
    )


# ═══════════════════════════════════════════════════════════════════════════
# 一键生成本体 — 从领域模板重建图本体数据
# ═══════════════════════════════════════════════════════════════════════════

async def generate_ontology_graph() -> dict:
    """串行增量同步原始本体图，副本空间不参与匹配或写入。"""
    from business.reasoning.forward_reason.graph_ops import generated_graph_transaction

    async with _ontology_generation_lock:
        async with generated_graph_transaction():
            return await _generate_ontology_graph()


async def _generate_ontology_graph() -> dict:
    """一键生成本体：按资产溯源键同步图数据库的原始本体数据。

    流程：
      1. 加载所有领域模板（ontol_domain_model）
      2. 每个模板按 ``source_id=资产 ID`` 创建或更新一个原始图节点：
         - name = 模板 name，ont_type = 关联本体模板 id（默认 M_ENTITY）
         - 属性 = 本体继承字段（ontol_model 骨架）+ 领域继承字段（ontol_domain_attr）
         - 值 = 各自 default（默认值），已有节点保留 snowflake ID
      3. 只操作 ``copy_version`` 为空的原始空间；推理副本完全不受影响。

    Returns:
        创建和更新的节点、关系统计。
    """
    from business.ontology import (
        load_domain_types, get_inherited_fields, get_domain_inherited_fields,
    )
    from business.reasoning.forward_reason.graph_ops import (
        delete_generated_base_edge,
        upsert_generated_base_edge,
        upsert_generated_base_node,
    )
    from business.upload.import_service import TYPE_TO_LABEL
    from business.tool.snowflake import SnowflakeGenerator

    # ── 1. 加载所有领域模板 ──
    domain_types = load_domain_types(force_refresh=True)

    # ── 2. 为每个模板增量同步原始节点 ──
    sf_gen = SnowflakeGenerator(worker_id=1, datacenter_id=1)
    nodes_created = 0
    nodes_updated = 0
    nodes_skipped = 0

    for domain_id, dt in domain_types.items():
        name = (dt.get("name") or "").strip()
        if not name:
            continue
        ont_type = dt.get("ontol_model_id") or "M_ENTITY"

        # 本体继承字段（技术骨架，含 default）
        onto_fields = get_inherited_fields(ont_type)
        # 领域继承字段（业务字段，含 default）
        domain_fields = get_domain_inherited_fields(domain_id)

        # 合并属性：先本体后领域（领域覆盖同名），值取 default
        props: dict = {}
        for code, finfo in onto_fields.items():
            props[code] = finfo.get("default", "")
        for code, finfo in domain_fields.items():
            props[code] = finfo.get("default", "")

        # 注入系统标注、资产溯源和资产版本。已有节点的雪花 ID 由 upsert 保留。
        props["snowflake_id"] = sf_gen.next_id()
        props["ontoL_verification_state"] = "0"
        props["ontoL_source_type"] = "0"
        props["ontoL_source_desc"] = ""
        props["domain"] = (get_domain(domain_id) or {}).get("code", "")
        # 模板ID：保存生成该节点所用的领域模板 ID
        props["template_id"] = domain_id
        props["source_id"] = domain_id
        props["version"] = int(dt.get("version") or 1)
        # 层级：按业务实体树层级计算（根=0，沿 domain_parent_id 上溯计数），覆盖默认 L0
        level_depth = 0
        level_visited = set()
        level_cursor = domain_id
        while level_cursor and level_cursor in domain_types and level_cursor not in level_visited:
            level_visited.add(level_cursor)
            parent_id = domain_types[level_cursor].get("parent_id")
            if parent_id and parent_id in domain_types:
                level_depth += 1
                level_cursor = parent_id
            else:
                break
        props["level"] = "L" + str(level_depth)
        mirror_template_fields(props, onto_fields)

        created = await upsert_generated_base_node(
            name, domain_id, props, ont_type, [TYPE_TO_LABEL.get(ont_type, "Entity")]
        )
        if created is None:
            nodes_skipped += 1
        elif created:
            nodes_created += 1
        else:
            nodes_updated += 1

    # ── 3. 增量同步实体父级关系边（继承：子→父；包含：父→子）──
    edges_created = 0
    edges_updated = 0
    edges_skipped = 0
    edges_deleted = 0
    expected_domain_edge_ids: set[str] = set()
    for domain_id, dt in domain_types.items():
        parent_id = dt.get("parent_id")
        if not parent_id or parent_id not in domain_types:
            if await delete_generated_base_edge(f"domain-parent:{domain_id}"):
                edges_deleted += 1
            continue
        relation_type = validate_domain_parent_relation_type(
            dt.get("parent_relation_type")
        )
        edge_props = {
            "snowflake_id": sf_gen.next_id(),
            "ontoL_verification_state": "0",
            "ontoL_source_type": "0",
            "ontoL_source_desc": "",
            "type": relation_type,
            "version": int(dt.get("version") or 1),
        }
        mirror_template_fields(edge_props, get_inherited_fields(relation_type))
        expected_domain_edge_ids.add(f"domain-parent:{domain_id}")
        subject_id, object_id = (
            (domain_id, parent_id)
            if relation_type == "R_SUBCLASS_OF"
            else (parent_id, domain_id)
        )
        created = await upsert_generated_base_edge(
            f"domain-parent:{domain_id}", subject_id, object_id,
            relation_type, edge_props,
        )
        if created is None:
            edges_skipped += 1
        elif created:
            edges_created += 1
        else:
            edges_updated += 1

    # ── 4. 增量同步特征本体节点（挂到所属实体 / 父特征本体）──
    from business.domain_model.feature_model import list_all_features, list_feature_attrs

    features = list_all_features()
    # 特征本体 ID → 特征信息映射（供父子连线）
    feature_by_id = {feat["id"]: feat for feat in features}
    expected_feature_edge_ids: set[str] = set()

    for feat in features:
        feat_name = (feat.get("name") or "").strip()
        if not feat_name:
            continue
        feat_ont_type = feat.get("ontol_model_id") or "M_BEHAVIOR"

        # 特征本体属性 = 该特征字段默认值（ontol_feature_attr：预设继承 + 自定义）
        feat_attrs = list_feature_attrs(feat["id"])
        feat_props: dict = {}
        for attr in feat_attrs:
            attr_code = attr.get("code")
            if attr_code:
                feat_props[attr_code] = attr.get("attr_default_value") or ""

        # 注入系统标注 + 雪花 ID + 模板 ID（特征本体模板 ID）
        feat_props["snowflake_id"] = sf_gen.next_id()
        feat_props["ontoL_verification_state"] = "0"
        feat_props["ontoL_source_type"] = "0"
        feat_props["ontoL_source_desc"] = ""
        feat_props["template_id"] = feat["id"]
        feat_props["source_id"] = feat["id"]
        feat_props["version"] = int(feat.get("version") or 1)
        feat_props["level"] = "L" + str(feat.get("feature_level") or 0)
        mirror_template_fields(feat_props, (a["code"] for a in feat_attrs if a.get("attr_is_system") == "1"))

        # 特征本体也按资产 ID 同步，允许与其他模板同名。
        created = await upsert_generated_base_node(
            feat_name, feat["id"], feat_props, feat_ont_type,
            [TYPE_TO_LABEL.get(feat_ont_type, "Entity")],
        )
        if created is None:
            nodes_skipped += 1
        elif created:
            nodes_created += 1
        else:
            nodes_updated += 1

    # 所有特征节点已完成同步后再建边，避免子特征本体先于父特征本体
    # 写入时出现端点尚不存在的顺序依赖。
    for feat in features:
        if not (feat.get("name") or "").strip():
            continue
        parent_feat_id = feat.get("feature_parent_id")
        if parent_feat_id and parent_feat_id in feature_by_id:
            if await delete_generated_base_edge(f"feature-owner:{feat['id']}"):
                edges_deleted += 1
            feat_edge_props = {
                "snowflake_id": sf_gen.next_id(),
                "ontoL_verification_state": "0",
                "ontoL_source_type": "0",
                "ontoL_source_desc": "",
                "type": "R_CONTAINS",
                "version": int(feat.get("version") or 1),
            }
            expected_feature_edge_ids.add(f"feature-parent:{feat['id']}")
            created = await upsert_generated_base_edge(
                f"feature-parent:{feat['id']}", parent_feat_id, feat["id"],
                "R_CONTAINS", feat_edge_props,
            )
            if created is None:
                edges_skipped += 1
            elif created:
                edges_created += 1
            else:
                edges_updated += 1
        else:
            feat_domain_id = feat.get("ontol_domain_model_id")
            if feat_domain_id and feat_domain_id in domain_types:
                if await delete_generated_base_edge(f"feature-parent:{feat['id']}"):
                    edges_deleted += 1
                rel_type = feat.get("relation_type") or "R_CONTAINS"
                feat_edge_props = {
                    "snowflake_id": sf_gen.next_id(),
                    "ontoL_verification_state": "0",
                    "ontoL_source_type": "0",
                    "ontoL_source_desc": "",
                    "type": rel_type,
                    "version": int(feat.get("version") or 1),
                }
                expected_feature_edge_ids.add(f"feature-owner:{feat['id']}")
                created = await upsert_generated_base_edge(
                    f"feature-owner:{feat['id']}", feat_domain_id, feat["id"],
                    rel_type, feat_edge_props,
                )
                if created is None:
                    edges_skipped += 1
                elif created:
                    edges_created += 1
                else:
                    edges_updated += 1
            else:
                if await delete_generated_base_edge(f"feature-parent:{feat['id']}"):
                    edges_deleted += 1
                if await delete_generated_base_edge(f"feature-owner:{feat['id']}"):
                    edges_deleted += 1

    # 节点保留作原始基线；仅清理已经删除资产或已解除关系的原始生成边。
    from business.reasoning.forward_reason.graph_ops import delete_stale_generated_base_edges

    edges_deleted += await delete_stale_generated_base_edges(
        "domain-parent:", expected_domain_edge_ids,
    )
    edges_deleted += await delete_stale_generated_base_edges(
        "feature-parent:", expected_feature_edge_ids,
    )
    edges_deleted += await delete_stale_generated_base_edges(
        "feature-owner:", expected_feature_edge_ids,
    )

    return {
        "nodes_created": nodes_created,
        "nodes_updated": nodes_updated,
        "nodes_skipped": nodes_skipped,
        "edges_created": edges_created,
        "edges_updated": edges_updated,
        "edges_skipped": edges_skipped,
        "edges_deleted": edges_deleted,
    }


# ═══════════════════════════════════════════════════════════════════════════
# 本体操作台 — 实体节点挂靠子本体（图数据库直操作）
# ═══════════════════════════════════════════════════════════════════════════

async def list_child_ontologies(node_sf: int) -> list[dict]:
    """列出实体节点的子本体（沿 R_CONTAINS 出边，ont_type != M_ENTITY）。

    Args:
        node_sf: 实体节点的 snowflake_id

    Returns:
        [{id, name, ont_type}, ...]
    """
    from business.reasoning.forward_reason.graph_ops import run_cypher

    result = await run_cypher(
        "MATCH (a)-[r:R_CONTAINS]->(b) WHERE a.snowflake_id = $sf AND b.ont_type <> 'M_ENTITY' "
        "RETURN b.snowflake_id AS id, b.name AS name, b.ont_type AS ont_type ORDER BY b.name",
        {"sf": node_sf},
    )
    return result.get("records", [])


async def attach_child_ontology(node_sf: int, ont_type: str, name: str) -> dict:
    """挂靠子本体：创建子本体节点（M_BEHAVIOR/M_EVENT 等）+ R_CONTAINS 边（实体→子本体）。

    Args:
        node_sf: 实体节点的 snowflake_id
        ont_type: 子本体类型（如 M_BEHAVIOR）
        name: 子本体名称

    Returns:
        {name, ont_type, entity_name}
    """
    from business.ontology import get_inherited_fields
    from business.reasoning.forward_reason.graph_ops import merge_node, merge_edge_by_name, get_node
    from business.upload.import_service import TYPE_TO_LABEL
    from business.tool.snowflake import SnowflakeGenerator

    # 取实体节点 name
    entity = await get_node(node_sf)
    if entity is None:
        raise ValueError(f"实体节点不存在: {node_sf}")
    entity_name = (entity.get("props") or {}).get("name", "")
    if not entity_name:
        raise ValueError(f"实体节点缺少 name: {node_sf}")

    name = (name or "").strip()
    if not name:
        raise ValueError("子本体名称不能为空")

    # 子本体属性 = 该类型继承字段默认值
    inherited = get_inherited_fields(ont_type)
    props = {code: finfo.get("default", "") for code, finfo in inherited.items()}

    sf_gen = SnowflakeGenerator(worker_id=1, datacenter_id=1)
    props["snowflake_id"] = sf_gen.next_id()
    props["ontoL_verification_state"] = "0"
    props["ontoL_source_type"] = "0"
    props["ontoL_source_desc"] = ""
    props["template_id"] = ont_type  # 子本体模板 ID = 其本体类型
    mirror_template_fields(props, inherited)

    # 建子本体节点
    await merge_node(name, props, ont_type, [TYPE_TO_LABEL.get(ont_type, "Entity")])

    # 建边：实体 → 子本体 (R_CONTAINS)
    edge_props = {
        "snowflake_id": sf_gen.next_id(),
        "ontoL_verification_state": "0",
        "ontoL_source_type": "0",
        "ontoL_source_desc": "",
        "type": "R_CONTAINS",
    }
    mirror_template_fields(edge_props, get_inherited_fields("R_CONTAINS"))
    await merge_edge_by_name(entity_name, name, "R_CONTAINS", edge_props)

    return {"name": name, "ont_type": ont_type, "entity_name": entity_name}
