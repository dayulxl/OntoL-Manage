"""
语义转换 通用 CRUD 服务层
=========================
为 ontol_semantic_mapping / ontol_semantic_mapping_type / ontol_scene_semantic_relation
三张表提供内部模块调用的通用接口。

所有 SQL 通过 BaseRepository 执行，本层只做数据变换。
返回 Python dict/list，不抛 HTTPException。

使用方式:
    from business.domain_model.semantic_service import list_semantic_types, list_semantic_mappings
"""

from typing import Optional

from business.tool.dateUtils import DateUtils
from business.tool.uuid_gen import new_id
from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver

# 三张表的 Repository 实例
_type_repo = BaseRepository(get_driver(), "ontol_semantic_mapping_type", pk="id", soft_delete=True)
_mapping_repo = BaseRepository(get_driver(), "ontol_semantic_mapping", pk="id", soft_delete=True)
_relation_repo = BaseRepository(get_driver(), "ontol_scene_semantic_relation", pk="id", soft_delete=True)


# ═══════════════════════════════════════════════════════════════════
# 语义分类 (ontol_semantic_mapping_type) CRUD
# ═══════════════════════════════════════════════════════════════════

def list_semantic_types() -> list[dict]:
    """列出所有语义分类（扁平列表）。"""
    return _type_repo.list_rows_sync(limit=500)


def get_semantic_type(type_id: str) -> dict | None:
    """获取单个语义分类详情。"""
    return _type_repo.get_by_id_sync(type_id)


def create_semantic_type(data: dict) -> str:
    """创建语义分类。必填: name。"""
    if not data.get("name"):
        raise ValueError("name 为必填字段")
    rid = data.get("id") or new_id()
    # 构建插入数据
    row = {
        "id": rid, "name": data["name"],
        "code": data.get("code", ""),
        "ontol_semantic_mapping_content": data.get("ontol_semantic_mapping_content"),
    }
    _type_repo.insert_sync(row)
    return rid


def update_semantic_type(type_id: str, data: dict) -> bool:
    """更新语义分类。"""
    updates = {}
    for k in ("name", "code", "ontol_semantic_mapping_content"):
        if k in data:
            updates[k] = data[k]
    if not updates:
        raise ValueError("没有可更新的字段")
    _type_repo.update_sync(type_id, updates)
    return True


def delete_semantic_type(type_id: str) -> bool:
    """软删除语义分类。"""
    _type_repo.delete_sync(type_id)
    return True


# ═══════════════════════════════════════════════════════════════════
# 语义翻译映射 (ontol_semantic_mapping) CRUD
# ═══════════════════════════════════════════════════════════════════

def list_semantic_mappings(*, scene_id: Optional[str] = None,
                           dictionary_type_id: Optional[str] = None) -> list[dict]:
    """列出语义映射，可按 scene_id 或 dictionary_type_id 筛选。"""
    where = {}
    if scene_id:
        where["scene_id"] = scene_id
    if dictionary_type_id:
        where["dictionary_type_id"] = dictionary_type_id
    return _mapping_repo.list_rows_sync(where=where or None, limit=1000)


def get_semantic_mapping(mapping_id: str) -> dict | None:
    """获取单条语义映射详情。"""
    return _mapping_repo.get_by_id_sync(mapping_id)


def create_semantic_mapping(data: dict) -> str:
    """创建语义映射。必填: scene_id, name。"""
    if not data.get("scene_id"):
        raise ValueError("scene_id 为必填字段")
    if not data.get("name"):
        raise ValueError("name 为必填字段")
    rid = data.get("id") or new_id()
    row = {
        "id": rid, "scene_id": data["scene_id"],
        "name": data["name"], "code": data.get("code", ""),
        "dictionary_type_id": data.get("dictionary_type_id"),
        "translation": data.get("translation"),
        "dictionary_content": data.get("dictionary_content"),
    }
    _mapping_repo.insert_sync(row)
    return rid


def update_semantic_mapping(mapping_id: str, data: dict) -> bool:
    """更新语义映射。"""
    updates = {}
    for k in ("name", "code", "scene_id", "dictionary_type_id", "translation", "dictionary_content"):
        if k in data:
            updates[k] = data[k]
    if not updates:
        raise ValueError("没有可更新的字段")
    _mapping_repo.update_sync(mapping_id, updates)
    return True


def delete_semantic_mapping(mapping_id: str) -> bool:
    """软删除语义映射。"""
    _mapping_repo.delete_sync(mapping_id)
    return True


# ═══════════════════════════════════════════════════════════════════
# 场景↔语义分类关联 (ontol_scene_semantic_relation) CRUD
# ═══════════════════════════════════════════════════════════════════

def list_semantic_relations(*, scene_id: Optional[str] = None) -> list[dict]:
    """列出场景-语义关联，可按 scene_id 筛选。"""
    where = {}
    if scene_id:
        where["scene_id"] = scene_id
    return _relation_repo.list_rows_sync(where=where or None, limit=500)


def create_semantic_relation(data: dict) -> str:
    """创建场景-语义关联。必填: scene_id。"""
    if not data.get("scene_id"):
        raise ValueError("scene_id 为必填字段")
    rid = data.get("id") or new_id()
    row = {
        "id": rid, "scene_id": data["scene_id"],
        "semantic_mapping_type_id": data.get("semantic_mapping_type_id"),
        "name": data.get("name", ""), "code": data.get("code", ""),
    }
    _relation_repo.insert_sync(row)
    return rid


def update_semantic_relation(relation_id: str, data: dict) -> bool:
    """更新场景-语义关联。"""
    updates = {}
    for k in ("name", "code", "scene_id", "semantic_mapping_type_id"):
        if k in data:
            updates[k] = data[k]
    if not updates:
        raise ValueError("没有可更新的字段")
    _relation_repo.update_sync(relation_id, updates)
    return True


def delete_semantic_relation(relation_id: str) -> bool:
    """软删除场景-语义关联。"""
    _relation_repo.delete_sync(relation_id)
    return True
