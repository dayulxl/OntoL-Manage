"""
特征本体模板 通用 CRUD 服务层
============================
为 ontol_feature_model 表提供内部模块调用的通用接口。

所有 SQL 通过 BaseRepository 执行，本层只做数据变换。
返回 Python dict/list，不抛 HTTPException。

使用方式:
    from business.domain_model import list_features, get_feature, create_feature
"""

from typing import Optional

from business.tool.dateUtils import DateUtils
from business.tool.uuid_gen import new_id
from business.dynamic_constant.attr_data_type_const import DATA_TYPE_CODES, DATA_TYPE_DEFAULT
from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver

_feature_repo = BaseRepository(get_driver(), "ontol_feature_model", pk="id", soft_delete=True)
_feature_attr_repo = BaseRepository(get_driver(), "ontol_feature_attr", pk="id", soft_delete=True)


# ═══════════════════════════════════════════════════════════════════════════
# 查询 — ontol_feature_model 表
# ═══════════════════════════════════════════════════════════════════════════

def list_features(
    *, where: Optional[dict] = None,
    order_by: str = "feature_level, id", limit: int = 500, offset: int = 0,
) -> list[dict]:
    return _feature_repo.list_rows_sync(where=where, order_by=order_by, limit=limit, offset=offset)


def list_all_features(*, where: Optional[dict] = None) -> list[dict]:
    features: list[dict] = []
    page_size = 500
    while True:
        page = list_features(where=where, limit=page_size, offset=len(features))
        features.extend(page)
        if len(page) < page_size:
            return features


def get_feature(feature_id: str) -> Optional[dict]:
    return _feature_repo.get_by_id_sync(feature_id)


def get_feature_by_code(code: str) -> Optional[dict]:
    rows = _feature_repo.list_rows_sync(where={"code": code}, limit=1)
    return rows[0] if rows else None


def count_features(where: Optional[dict] = None) -> int:
    return _feature_repo.count_sync(where=where)


# ═══════════════════════════════════════════════════════════════════════════
# 写入 — ontol_feature_model 表
# ═══════════════════════════════════════════════════════════════════════════

def _clear_cache():
    from business.ontology import clear_domain_cache
    clear_domain_cache()


def _bump_feature_version(feature_id: str) -> None:
    """记录特征资产内容变更，供原始图增量生成携带版本。"""
    get_driver().execute_sync(
        "UPDATE ontol_feature_model SET version=COALESCE(version, 0) + 1 "
        "WHERE id=? AND delete_flag='0'",
        (feature_id,),
    )


def _require_feature(feature_id: str) -> dict:
    feature = get_feature(feature_id)
    if feature is None:
        raise ValueError(f"特征本体不存在: {feature_id}")
    return feature


def _require_feature_owner(domain_id: str) -> dict:
    from business.domain_model.domain_service import get_domain

    domain = get_domain(domain_id)
    if domain is None:
        raise ValueError(f"所属实体不存在: {domain_id}")
    if domain.get("ontol_model_id") != "M_ENTITY":
        raise ValueError("特征本体只能挂载到实体本体")
    return domain


def _require_feature_ontology_type(ontol_model_id: str) -> str:
    """特征本体只能使用具体的非实体节点本体，关系本体不能作为特征节点。"""
    model_id = (ontol_model_id or "").strip().upper()
    if not model_id:
        raise ValueError("特征本体必须选择非实体本体类型")
    if not model_id.startswith("M_") or model_id in {"M_ENTITY", "M_ROOT"}:
        raise ValueError("特征本体必须选择具体的非实体节点本体类型")
    model = get_driver().fetchone_sync(
        "SELECT id FROM ontol_model WHERE id=? AND delete_flag='0'", (model_id,),
    )
    if model is None:
        raise ValueError(f"本体类型不存在: {model_id}")
    return model_id


def _collect_feature_subtree_ids(feature_id: str) -> list[str]:
    """收集活跃特征子树，保留每个特征资产自身 ID。"""
    children_by_parent: dict[str, list[str]] = {}
    for feature in list_all_features():
        parent_id = (feature.get("feature_parent_id") or "").strip()
        if parent_id:
            children_by_parent.setdefault(parent_id, []).append(feature["id"])

    result: list[str] = []
    pending = [feature_id]
    seen: set[str] = set()
    while pending:
        current_id = pending.pop()
        if current_id in seen:
            continue
        seen.add(current_id)
        result.append(current_id)
        pending.extend(children_by_parent.get(current_id, []))
    return result


def _move_feature_subtree_owner(feature_ids: list[str], domain_id: str) -> None:
    """原子迁移整棵特征子树的实体归属，同时递增每个资产版本。"""
    if not feature_ids:
        return
    placeholders = ",".join("?" for _ in feature_ids)
    get_driver().execute_sync(
        "UPDATE ontol_feature_model SET ontol_domain_model_id=?, "
        "version=COALESCE(version, 0) + 1, update_time=? "
        f"WHERE delete_flag='0' AND id IN ({placeholders})",
        (domain_id, DateUtils.now(), *feature_ids),
    )


def _validate_feature_attachment(
    *, feature_id: Optional[str], domain_id: str, parent_feature_id: str,
) -> None:
    _require_feature_owner(domain_id)
    if not parent_feature_id:
        return
    if feature_id and parent_feature_id == feature_id:
        raise ValueError("特征本体不能挂载到自身")
    parent = _require_feature(parent_feature_id)
    if parent.get("ontol_domain_model_id") != domain_id:
        raise ValueError("父特征本体必须属于同一实体")

    visited = {feature_id} if feature_id else set()
    cursor = parent
    while cursor.get("feature_parent_id"):
        parent_id = cursor["feature_parent_id"]
        if parent_id in visited:
            raise ValueError("特征本体不能形成循环父子关系")
        visited.add(parent_id)
        cursor = _require_feature(parent_id)


def create_feature(data: dict) -> str:
    if not data.get("name") or not data.get("code"):
        raise ValueError("name 和 code 为必填字段")
    ontol_model_id = _require_feature_ontology_type(data.get("ontol_model_id") or "")
    rid = data.get("id") or new_id()
    domain_id = (data.get("ontol_domain_model_id") or "").strip()
    parent_feature_id = (data.get("domain_parent_id") or data.get("feature_parent_id") or "").strip()
    if not domain_id:
        raise ValueError("特征本体必须挂载到实体本体")
    _validate_feature_attachment(
        feature_id=rid, domain_id=domain_id, parent_feature_id=parent_feature_id,
    )
    _feature_repo.insert_sync({
        "id": rid, "name": data["name"], "code": data["code"],
        "feature_parent_id": parent_feature_id,
        "feature_level": data.get("domain_level", 0),
        "feature_description": data.get("domain_description", ""),
        "feature_synonym": data.get("domain_synonym", ""),
        "ontol_domain_model_id": domain_id,
        "ontol_model_id": ontol_model_id,
        "db_dynamic_source": data.get("db_dynamic_source", ""),
        "relation_type": data.get("relation_type", ""),
        "version": 1,
        "create_user": data.get("create_user", ""),
        "update_user": data.get("update_user", ""),
    })
    # 新建时继承本体模板的字段（写入 ontol_feature_attr）；修改不继承
    if ontol_model_id:
        sync_feature_preset_fields(rid, ontol_model_id, data.get("preset_defaults"))
    _clear_cache()
    return rid


def _insert_statement(table: str, values: dict) -> tuple[str, tuple]:
    columns = ", ".join(f'"{key}"' for key in values)
    placeholders = ", ".join("?" for _ in values)
    return f"INSERT INTO {table} ({columns}) VALUES ({placeholders})", tuple(values.values())


def create_feature_with_fields(data: dict, custom_fields: list[dict]) -> str:
    """Create a feature, its inherited fields, and custom fields in one transaction."""
    from business.ontology import get_inherited_fields

    name = str(data.get("name") or "").strip()
    code = str(data.get("code") or "").strip()
    if not name or not code:
        raise ValueError("name 和 code 为必填字段")
    model_id = _require_feature_ontology_type(data.get("ontol_model_id") or "")
    feature_id = new_id()
    domain_id = str(data.get("ontol_domain_model_id") or "").strip()
    parent_id = str(data.get("feature_parent_id") or "").strip()
    _validate_feature_attachment(feature_id=feature_id, domain_id=domain_id, parent_feature_id=parent_id)
    fields = get_inherited_fields(model_id)
    defaults = data.get("preset_defaults") or {}
    if not isinstance(defaults, dict):
        raise ValueError("系统字段默认值格式无效")
    known_codes = set(fields)
    statements = [_insert_statement("ontol_feature_model", {
        "id": feature_id, "name": name, "code": code,
        "feature_parent_id": parent_id, "feature_level": data.get("domain_level", 0),
        "feature_description": data.get("domain_description", ""),
        "feature_synonym": data.get("domain_synonym", ""),
        "ontol_domain_model_id": domain_id, "ontol_model_id": model_id,
        "db_dynamic_source": data.get("db_dynamic_source", ""),
        "relation_type": data.get("relation_type", ""), "version": 1,
    })]
    for field_code, info in fields.items():
        statements.append(_insert_statement("ontol_feature_attr", {
            "id": new_id(), "feature_model_id": feature_id,
            "name": info.get("name") or field_code, "code": field_code,
            "attr_data_type": info.get("data_type") or DATA_TYPE_DEFAULT,
            "attr_length": info.get("length") or "",
            "attr_required": info.get("required") or "0",
            "attr_default_value": defaults.get(field_code, info.get("default") or ""),
            "attr_is_system": "1" if field_code.startswith("ontoL_") else "0",
            "attr_order": info.get("order") or 0,
            "attr_desc": info.get("desc") or "", "attr_format": info.get("format") or "0",
            "create_user": "system",
        }))
    for field in custom_fields:
        if not isinstance(field, dict):
            raise ValueError("自定义字段格式无效")
        values = _validate_custom_attr(feature_id, field)
        field_code = values.get("code")
        if not values.get("name") or not field_code:
            raise ValueError("自定义字段名称和编码不能为空")
        if field_code in known_codes:
            raise ValueError(f"字段编码已存在: {field_code}")
        known_codes.add(field_code)
        statements.append(_insert_statement("ontol_feature_attr", {
            "id": new_id(), "feature_model_id": feature_id, **values,
        }))
    get_driver().execute_transaction_sync(statements)
    _clear_cache()
    return feature_id


def save_feature_with_fields(feature_id: str, data: dict, fields: list[dict]) -> bool:
    """Atomically update feature metadata and the supplied changed fields."""
    _require_feature(feature_id)
    name = str(data.get("name") or "").strip()
    code = str(data.get("code") or "").strip()
    if not name or not code:
        raise ValueError("name 和 code 为必填字段")
    statements: list[tuple[str, tuple]] = []
    seen_ids: set[str] = set()
    target_codes = {row["id"]: row["code"] for row in list_feature_attrs(feature_id)}
    for field in fields:
        if not isinstance(field, dict) or not field.get("id"):
            raise ValueError("字段 ID 无效")
        field_id = field["id"]
        if field_id in seen_ids:
            raise ValueError("字段 ID 重复")
        seen_ids.add(field_id)
        existing = get_feature_attr(field_id)
        if existing is None or existing["feature_model_id"] != feature_id:
            raise ValueError("字段不属于当前特征本体")
        changes = field.get("changes")
        if not isinstance(changes, dict) or not changes:
            raise ValueError("字段修改内容无效")
        if existing["code"].startswith("ontoL_"):
            if set(changes) != {"default"}:
                raise PermissionError("系统预设字段仅默认值可修改")
            values = {"attr_default_value": str(changes["default"] or "")}
        else:
            if set(changes) - {"name", "code", "data_type", "length", "digit", "is_only", "format", "required", "default", "description", "check", "check_val", "check_msg"}:
                raise ValueError("包含不支持的字段修改")
            values = _validate_custom_attr(feature_id, changes, existing)
        target_codes[field_id] = values.get("code", existing["code"])
        sets = ", ".join(f'"{key}"=?' for key in values)
        statements.append((
            f"UPDATE ontol_feature_attr SET {sets}, update_time=? WHERE id=? AND feature_model_id=? AND delete_flag='0'",
            (*values.values(), DateUtils.now(), field_id, feature_id),
        ))
    if len(set(target_codes.values())) != len(target_codes):
        raise ValueError("字段编码已存在")
    statements.insert(0, (
        "UPDATE ontol_feature_model SET name=?, code=?, feature_description=?, "
        "version=COALESCE(version, 0)+1, update_time=? WHERE id=? AND delete_flag='0'",
        (name, code, str(data.get("feature_description") or "").strip(), DateUtils.now(), feature_id),
    ))
    get_driver().execute_transaction_sync(statements)
    _clear_cache()
    return True


def sync_feature_preset_fields(feature_id: str, ontol_model_id: str, default_overrides: Optional[dict] = None) -> int:
    """新建特征本体时，把本体模板（ontol_model_id）的继承字段写入 ontol_feature_attr。

    Args:
        feature_id: 特征本体 ID
        ontol_model_id: 本体模板 ID（如 M_BEHAVIOR）
        default_overrides: 字段 code → 默认值 覆盖（新建时预览里修改的默认值）

    Returns:
        继承写入的字段数量
    """
    from business.ontology import get_inherited_fields
    fields = get_inherited_fields(ontol_model_id)
    if not fields:
        return 0
    default_overrides = default_overrides or {}
    existing_codes = {a["code"] for a in list_feature_attrs(feature_id)}
    cnt = 0
    for code, finfo in fields.items():
        if code in existing_codes:
            continue
        _feature_attr_repo.insert_sync({
            "id": new_id(), "feature_model_id": feature_id,
            "name": finfo.get("name") or code, "code": code,
            "attr_data_type": finfo.get("data_type") or DATA_TYPE_DEFAULT,
            "attr_length": finfo.get("length") or "",
            "attr_required": finfo.get("required") or "0",
            "attr_default_value": default_overrides.get(code, finfo.get("default") or ""),
            "attr_is_system": "1" if code.startswith("ontoL_") else "0", "attr_order": finfo.get("order") or 0,
            "attr_desc": finfo.get("desc") or "",
            "attr_format": finfo.get("format") or "0",
            "check": finfo.get("check") or "",
            "check_val": finfo.get("check_val") or "",
            "check_msg": finfo.get("check_msg") or "",
            "create_user": "system",
        })
        cnt += 1
    if cnt:
        _clear_cache()
    return cnt


def update_feature(feature_id: str, data: dict) -> bool:
    if not data:
        raise ValueError("没有要更新的字段")
    feature = _require_feature(feature_id)
    skip_keys = {"id", "create_time", "create_user", "delete_flag", "is_system", "ontol_model_id", "version"}
    # 前向兼容：domain_* 参数映射到 feature_* 列名
    key_map = {
        "domain_parent_id": "feature_parent_id",
        "domain_level": "feature_level",
        "domain_description": "feature_description",
        "domain_synonym": "feature_synonym",
        "ontol_domain_model_id": "ontol_domain_model_id",
    }
    updates = {}
    for k, v in data.items():
        if k in skip_keys:
            continue
        col = key_map.get(k, k)
        updates[col] = v
    if "ontol_model_id" in data:
        _require_feature_ontology_type(data["ontol_model_id"])

    owner_changed = False
    target_domain_id = feature.get("ontol_domain_model_id") or ""
    if "ontol_domain_model_id" in updates or "feature_parent_id" in updates:
        domain_value = (
            updates["ontol_domain_model_id"]
            if "ontol_domain_model_id" in updates
            else feature.get("ontol_domain_model_id")
        )
        parent_value = (
            updates["feature_parent_id"]
            if "feature_parent_id" in updates
            else feature.get("feature_parent_id")
        )
        domain_id = (domain_value or "").strip()
        parent_feature_id = (parent_value or "").strip()
        if not domain_id:
            raise ValueError("特征本体必须挂载到实体本体")
        _validate_feature_attachment(
            feature_id=feature_id,
            domain_id=domain_id,
            parent_feature_id=parent_feature_id,
        )
        owner_changed = domain_id != (feature.get("ontol_domain_model_id") or "")
        target_domain_id = domain_id

    # 跨实体移动时，子特征仍是独立资产/图节点，但必须整体迁移到同一实体归属。
    # 如果当前节点仍挂在旧实体的父特征下，前面的校验会拒绝请求；调用方需先脱离或重挂。
    if owner_changed:
        subtree_ids = _collect_feature_subtree_ids(feature_id)
        _move_feature_subtree_owner(subtree_ids, target_domain_id)
        updates.pop("ontol_domain_model_id", None)

    if updates:
        _feature_repo.update_sync(feature_id, updates)
    if not owner_changed:
        _bump_feature_version(feature_id)
    _clear_cache()
    return True


def delete_feature(feature_id: str, *, soft: bool = True) -> bool:
    _require_feature(feature_id)
    delete_ids = _collect_feature_subtree_ids(feature_id)
    statements: list[tuple[str, tuple]] = []
    for fid in reversed(delete_ids):
        if soft:
            statements.append((
                "UPDATE ontol_feature_attr SET delete_flag='1' "
                "WHERE feature_model_id=? AND delete_flag='0'", (fid,),
            ))
            statements.append((
                "UPDATE ontol_feature_model SET delete_flag='1' "
                "WHERE id=? AND delete_flag='0'", (fid,),
            ))
        else:
            statements.append(("DELETE FROM ontol_feature_attr WHERE feature_model_id=?", (fid,)))
            statements.append(("DELETE FROM ontol_feature_model WHERE id=?", (fid,)))
    get_driver().execute_transaction_sync(statements)
    _clear_cache()
    return True


# ═══════════════════════════════════════════════════════════════════════════
# 节点 CRUD — ontol_feature_attr 表 (name + code + feature_model_id)
# ═══════════════════════════════════════════════════════════════════════════

def list_feature_attrs(feature_model_id: str) -> list[dict]:
    attrs: list[dict] = []
    page_size = 200
    while True:
        page = _feature_attr_repo.list_rows_sync(
            where={"feature_model_id": feature_model_id},
            order_by="attr_order, code", limit=page_size, offset=len(attrs),
        )
        attrs.extend(page)
        if len(page) < page_size:
            return attrs


def get_feature_attr(node_id: str) -> Optional[dict]:
    return _feature_attr_repo.get_by_id_sync(node_id)


def _validate_custom_attr(feature_model_id: str, data: dict, existing: Optional[dict] = None) -> dict:
    values = {}
    if "name" in data:
        values["name"] = str(data["name"] or "").strip()
        if not values["name"]:
            raise ValueError("字段名称不能为空")
    if "code" in data:
        code = str(data["code"] or "").strip()
        if not code:
            raise ValueError("字段编码不能为空")
        if code.startswith("ontoL_"):
            raise ValueError("ontoL_ 前缀保留给系统预设字段")
        same_code = _feature_attr_repo.list_rows_sync(
            where={"feature_model_id": feature_model_id, "code": code}, limit=1,
        )
        if same_code and (existing is None or same_code[0]["id"] != existing["id"]):
            raise ValueError("字段编码已存在")
        values["code"] = code
    if "data_type" in data:
        data_type = str(data["data_type"] or "")
        if data_type not in DATA_TYPE_CODES and (existing is None or data_type != existing.get("attr_data_type")):
            raise ValueError("不支持的字段类型")
        values["attr_data_type"] = data_type
    if "required" in data:
        required = str(data["required"])
        if required not in {"0", "1"}:
            raise ValueError("必填设置无效")
        values["attr_required"] = required
    if "length" in data:
        length = str(data["length"] or "").strip()
        if length and (not length.isascii() or not length.isdecimal() or int(length) < 1 or len(length) > 10):
            raise ValueError("字段长度必须是正整数")
        values["attr_length"] = length
    if "digit" in data:
        digit = str(data["digit"] or "").strip()
        if digit and (not digit.isascii() or not digit.isdecimal() or len(digit) > 10):
            raise ValueError("小数位必须是非负整数")
        values["attr_digit"] = digit
    if "is_only" in data:
        is_only = str(data["is_only"])
        if is_only not in {"0", "1"}:
            raise ValueError("唯一设置无效")
        values["attr_is_only"] = is_only
    if "format" in data:
        fmt = str(data["format"] or "").strip()
        if len(fmt) > 100:
            raise ValueError("字段格式不能超过 100 个字符")
        values["attr_format"] = fmt or "0"
    if "default" in data:
        values["attr_default_value"] = str(data["default"] or "")
    if "description" in data:
        values["attr_desc"] = str(data["description"] or "").strip()
    for key in ("check", "check_val", "check_msg"):
        if key in data:
            value = str(data[key] or "").strip()
            if len(value) > 500:
                raise ValueError("检查规则不能超过 500 个字符")
            values[key] = value
    return values


def create_feature_attr(feature_model_id: str, data: dict) -> str:
    _require_feature(feature_model_id)
    values = _validate_custom_attr(feature_model_id, data)
    if not values.get("code"):
        raise ValueError("字段编码不能为空")
    values.setdefault("name", values["code"])
    rid = new_id()
    _feature_attr_repo.insert_sync({
        "id": rid, "feature_model_id": feature_model_id,
        **values,
        "order": data.get("order", 0),
        "ontol_model_id": data.get("ontol_model_id") or "",
    })
    _bump_feature_version(feature_model_id)
    _clear_cache()
    return rid


def update_feature_attr(node_id: str, data: dict, *, expected_feature_id: Optional[str] = None) -> bool:
    existing = get_feature_attr(node_id)
    if existing is None:
        raise ValueError(f"字段不存在: {node_id}")
    if expected_feature_id is not None and existing["feature_model_id"] != expected_feature_id:
        raise ValueError("字段不属于当前特征本体")
    # 预设字段（继承）仅默认值可修改，其余属性锁定
    if existing.get("code", "").startswith("ontoL_"):
        if set(data) != {"default"}:
            raise PermissionError("系统预设字段仅默认值可修改")
        _feature_attr_repo.update_sync(node_id, {"attr_default_value": data["default"]})
        _bump_feature_version(existing["feature_model_id"])
        _clear_cache()
        return True
    updates = _validate_custom_attr(existing["feature_model_id"], data, existing)
    for key in ("order", "ontol_model_id"):
        if key in data:
            updates[key] = data[key]
    if not updates:
        raise ValueError("没有可更新的字段")
    _feature_attr_repo.update_sync(node_id, updates)
    _bump_feature_version(existing["feature_model_id"])
    _clear_cache()
    return True


def delete_feature_attr(
    node_id: str, *, soft: bool = True, expected_feature_id: Optional[str] = None,
) -> bool:
    existing = get_feature_attr(node_id)
    if existing is None:
        raise ValueError(f"字段不存在: {node_id}")
    if expected_feature_id is not None and existing["feature_model_id"] != expected_feature_id:
        raise ValueError("字段不属于当前特征本体")
    if existing.get("code", "").startswith("ontoL_"):
        raise PermissionError("系统预设字段不可删除")
    _feature_attr_repo.delete_sync(node_id, soft=soft)
    _bump_feature_version(existing["feature_model_id"])
    _clear_cache()
    return True


# ═══════════════════════════════════════════════════════════════════════════
# 继承链查询 — 委托 business.ontology 缓存层
# ═══════════════════════════════════════════════════════════════════════════

def get_feature_with_fields(feature_id: str) -> Optional[dict]:
    from business.ontology.template_service import get_feature_fields as _get
    try:
        return _get(feature_id)
    except ValueError:
        return None
