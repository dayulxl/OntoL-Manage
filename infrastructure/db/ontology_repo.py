"""
本体模型 Repository
-----------------
ontol_model / ontol_model_attr 两张表的数据访问层。
通过 DatabaseDriver 抽象接口访问数据库，不 import 具体 DB 驱动。
"""

from datetime import datetime
from typing import Optional

from infrastructure.db.db_driver import DatabaseDriver
from infrastructure.db.base_repo import BaseRepository
from business.dynamic_constant.attr_data_type_const import DATA_TYPE_DEFAULT


class OntologyRepo:
    """
    ontol_model + ontol_model_attr 的数据访问层。

    内部使用两个 BaseRepository 实例:
        - model_repo  → ontol_model (软删除, 自动时间戳)
        - attr_repo   → ontol_model_attr (软删除, 自动时间戳)

    所有查询以逻辑删除过滤（delete_flag='0'）为基础。
    """

    def __init__(self, backend: DatabaseDriver):
        self._backend = backend
        self.model = BaseRepository(backend, "ontol_model", pk="id", soft_delete=True, auto_timestamps=True)
        self.attr = BaseRepository(backend, "ontol_model_attr", pk="id", soft_delete=True, auto_timestamps=False)

    # ==================================================================
    # 树形查询 (递归 CTE)
    # ==================================================================

    async def get_tree(self, root_id: Optional[str] = None) -> list[dict]:
        """递归 CTE 获取完整树。root_id=None 从根节点开始。"""
        if root_id:
            return await self._backend.fetchall(
                """
                WITH RECURSIVE tree AS (
                    SELECT m.*, 0 AS depth
                    FROM ontol_model m
                    WHERE m.id = ? AND m.delete_flag = '0'
                    UNION ALL
                    SELECT m.*, t.depth + 1
                    FROM ontol_model m
                    INNER JOIN tree t ON m.ontol_parent_id = t.id
                    WHERE m.delete_flag = '0'
                )
                SELECT * FROM tree ORDER BY depth, ontol_data_type, name
                """,
                (root_id,),
            )
        return await self._backend.fetchall(
            """
            WITH RECURSIVE tree AS (
                SELECT m.*, 0 AS depth
                FROM ontol_model m
                WHERE m.ontol_parent_id IS NULL AND m.delete_flag = '0'
                UNION ALL
                SELECT m.*, t.depth + 1
                FROM ontol_model m
                INNER JOIN tree t ON m.ontol_parent_id = t.id
                WHERE m.delete_flag = '0'
            )
            SELECT * FROM tree ORDER BY depth, ontol_data_type, name
            """
        )

    async def get_children(self, parent_id: str) -> list[dict]:
        """获取直接子节点。"""
        return await self.model.list_rows(where={"ontol_parent_id": parent_id}, order_by="ontol_data_type, name")

    # ==================================================================
    # 模型 + 属性 复合查询
    # ==================================================================

    async def get_model_with_attrs(self, model_id: str) -> Optional[dict]:
        """获取本体模型及其所有属性字段（一次返回）。"""
        model = await self.model.get_by_id(model_id)
        if not model:
            return None
        attrs = await self.attr.list_rows(where={"ontol_model_id": model_id}, order_by="attr_is_system DESC, attr_order, code")
        model["attributes"] = attrs
        return model

    async def get_full_tree_with_attrs(self, root_id: Optional[str] = None) -> list[dict]:
        """获取完整树，每个节点附带属性字段。"""
        tree = await self.get_tree(root_id)
        # 批量获取所有 model 的属性
        model_ids = [node["id"] for node in tree]
        if not model_ids:
            return tree

        placeholders = ", ".join(["?" for _ in model_ids])
        attrs = await self._backend.fetchall(
            f"""
            SELECT * FROM ontol_model_attr
            WHERE ontol_model_id IN ({placeholders}) AND delete_flag = '0'
            ORDER BY attr_is_system DESC, attr_order, code
            """,
            tuple(model_ids),
        )
        attr_map: dict[str, list] = {}
        for a in attrs:
            attr_map.setdefault(a["ontol_model_id"], []).append(a)

        for node in tree:
            node["attributes"] = attr_map.get(node["id"], [])
        return tree

    async def get_attrs_by_model(self, model_id: str, *, is_system: Optional[str] = None) -> list[dict]:
        """获取模型属性列表。"""
        where = {"ontol_model_id": model_id}
        if is_system:
            where["attr_is_system"] = is_system
        return await self.attr.list_rows(where=where, order_by="attr_is_system DESC, attr_order, code")

    # ==================================================================
    # 搜索
    # ==================================================================

    async def search_models(self, keyword: str, limit: int = 50) -> list[dict]:
        """按名称/描述模糊搜索本体模型。"""
        return await self.model.search(
            keyword,
            columns=["name", "ontol_model_desc"],
            limit=limit,
        )

    # ==================================================================
    # 统计
    # ==================================================================

    async def get_stats(self) -> dict:
        """获取全局统计：本体模型 + 词典 + 场景。"""
        row = await self._backend.fetchone(
            """
            SELECT
                (SELECT count(*) FROM ontol_model WHERE delete_flag='0')        AS model_count,
                (SELECT count(*) FROM ontol_model_attr WHERE delete_flag='0')    AS attr_count,
                (SELECT count(*) FROM ontol_model_scene WHERE delete_flag='0')   AS scene_count,
                (SELECT count(*) FROM ontol_scene_prompt WHERE delete_flag='0')  AS prompt_count,
                (SELECT count(*) FROM ontol_scene_dictionary WHERE delete_flag='0') AS dict_count,
                (SELECT count(*) FROM ontol_dictionary_type WHERE delete_flag='0')  AS dict_type_count,
                (SELECT count(*) FROM ontol_scene_dictionary_relation WHERE delete_flag='0') AS dict_rel_count
            """
        )
        return row if row else {
            "model_count": 0, "attr_count": 0, "scene_count": 0,
            "prompt_count": 0, "dict_count": 0, "dict_type_count": 0, "dict_rel_count": 0,
        }


# =========================================================================
# [FEAT] SQLite 同步写操作 — 批量导入模型 & 字段
# =========================================================================

from business.tool.uuid_gen import new_id
from datetime import datetime as _datetime

from infrastructure.db.db_driver import get_driver


def _now() -> str:
    from business.tool.dateUtils import DateUtils
    return DateUtils.now()


def batch_insert_models(
    models: list[dict],
    table: str = "ontol_model",
    parent_col: str = "ontol_parent_id",
    desc_col: str = "ontol_model_desc",
) -> int:
    """批量插入本体模型 — service 传对象，DB 层拼 SQL 执行。"""
    backend = get_driver()
    now = _now()
    created = 0
    for m in models:
        rid = m.get("id") or new_id()
        backend.execute_sync(
            f"INSERT INTO [{table}] "
            f"(id, name, code, {parent_col}, ontol_data_type, {desc_col}, "
            f" ontol_model_status, create_time, delete_flag) "
            f"VALUES (?,?,?,?,?,?,?,?,?)",
            (rid, m["name"], m["code"], m.get("parent_id"),
             m.get("type_code", ""), m.get("desc", ""), "0", now, "0"),
        )
        created += 1
    return created


def list_existing_codes(table: str = "ontol_model") -> set[str]:
    """查询表中已有编码集合 — 用于导入前查重。"""
    backend = get_driver()
    rows = backend.fetchall_sync(
        f"SELECT code FROM [{table}] WHERE delete_flag='0'"
    )
    return {r["code"] for r in rows}


def batch_insert_attrs(attrs: list[dict], model_id: str, attr_mapping: str = "00") -> int:
    """批量插入字段 — service 传对象，DB 层拼 SQL 执行。

    attr_mapping='00' → ontol_model_attr (本体模板)
    attr_mapping='01' → ontol_domain_attr (领域模板，无 attr_mapping 列)
    attr_mapping='02' → ontol_feature_attr (行为主体模板)
    """
    backend = get_driver()
    now = _now()
    created = 0

    if attr_mapping == "01":
        for a in attrs:
            rid = new_id()
            backend.execute_sync(
                "INSERT INTO ontol_domain_attr "
                "(id, domain_model_id, name, code, attr_data_type, attr_length, "
                " attr_required, attr_is_only, attr_default_value, attr_desc, "
                " attr_format, \"check\", check_val, check_msg, attr_is_system, create_time, delete_flag) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'0')",
                (rid, model_id, a.get("name", a.get("code", "")), a["code"],
                 a.get("data_type", DATA_TYPE_DEFAULT), a.get("length", ""),
                 a.get("required", "0"), a.get("is_only", "0"),
                 a.get("default", ""), a.get("desc", ""),
                 a.get("format", "0"), a.get("check", ""), a.get("check_val", ""), a.get("check_msg", ""),
                 "0", now),
            )
            created += 1
    elif attr_mapping == "02":
        for a in attrs:
            rid = new_id()
            backend.execute_sync(
                "INSERT INTO ontol_feature_attr "
                "(id, feature_model_id, name, code, attr_data_type, attr_length, "
                " attr_required, attr_is_only, attr_default_value, attr_desc, "
                " attr_format, \"check\", check_val, check_msg, attr_is_system, create_time, delete_flag) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'0')",
                (rid, model_id, a.get("name", a.get("code", "")), a["code"],
                 a.get("data_type", DATA_TYPE_DEFAULT), a.get("length", ""),
                 a.get("required", "0"), a.get("is_only", "0"),
                 a.get("default", ""), a.get("desc", ""),
                 a.get("format", "0"), a.get("check", ""), a.get("check_val", ""), a.get("check_msg", ""),
                 "0", now),
            )
            created += 1
    else:
        # 写入 ontol_model_attr 表（本体模板）
        for a in attrs:
            rid = new_id()
            backend.execute_sync(
                "INSERT INTO ontol_model_attr "
                "(id, ontol_model_id, name, code, attr_data_type, attr_length, "
                " attr_required, attr_is_only, attr_default_value, attr_desc, "
                " attr_format, \"check\", check_val, check_msg, "
                " attr_is_system, attr_mapping, create_time, delete_flag) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'0')",
                (rid, model_id, a.get("name", a.get("code", "")), a["code"],
                 a.get("data_type", DATA_TYPE_DEFAULT), a.get("length", ""),
                 a.get("required", "0"), a.get("is_only", "0"),
                 a.get("default", ""), a.get("desc", ""),
                 a.get("format", "0"), a.get("check", ""),
                 a.get("check_val", ""), a.get("check_msg", ""),
                 "0", attr_mapping, now),
            )
            created += 1
    return created


def update_attr_by_code(model_id: str, code: str, updates: dict, attr_mapping: str = "00") -> bool:
    """按 model_id + code 更新字段。

    Args:
        model_id: 模型ID
        code: 字段编码
        updates: 要更新的字段键值对
        attr_mapping: '00'=本体字段（ontol_model_attr.ontol_model_id）
                      '01'=领域字段（ontol_domain_attr.domain_model_id）
    """
    field_map = {
        "name": "name", "data_type": "attr_data_type", "length": "attr_length",
        "required": "attr_required", "is_only": "attr_is_only",
        "default": "attr_default_value", "desc": "attr_desc",
        "format": "attr_format",
        "check": "check", "check_val": "check_val", "check_msg": "check_msg",
    }
    sets, vals = [], []
    for ek, col in field_map.items():
        if ek in updates and updates[ek] is not None:
            sets.append(f'"{col}"=?')
            vals.append(updates[ek])
    if not sets:
        return False
    vals.extend([model_id, code])
    backend = get_driver()
    if attr_mapping == "01":
        backend.execute_sync(
            f"UPDATE ontol_domain_attr SET {', '.join(sets)} "
            f"WHERE domain_model_id=? AND code=?", tuple(vals))
    elif attr_mapping == "02":
        backend.execute_sync(
            f"UPDATE ontol_feature_attr SET {', '.join(sets)} "
            f"WHERE feature_model_id=? AND code=?", tuple(vals))
    else:
        # 本体字段 — 更新 ontol_model_attr
        backend.execute_sync(
            f"UPDATE ontol_model_attr SET {', '.join(sets)} "
            f"WHERE ontol_model_id=? AND code=?", tuple(vals))
    return True


def delete_attr_by_code(model_id: str, code: str, attr_mapping: str = "00") -> bool:
    """按 model_id + code 删除字段。

    Args:
        model_id: 模型ID
        code: 字段编码
        attr_mapping: '00'=本体字段（ontol_model_attr）/ '01'=领域字段（ontol_domain_attr）
    """
    backend = get_driver()
    if attr_mapping == "01":
        backend.execute_sync(
            "DELETE FROM ontol_domain_attr WHERE domain_model_id=? AND code=? AND attr_is_system!='1'",
            (model_id, code))
    elif attr_mapping == "02":
        backend.execute_sync(
            "DELETE FROM ontol_feature_attr WHERE feature_model_id=? AND code=? AND attr_is_system!='1'",
            (model_id, code))
    else:
        # 本体字段 — 从 ontol_model_attr 删除
        backend.execute_sync(
            "DELETE FROM ontol_model_attr WHERE ontol_model_id=? AND code=? AND attr_is_system!='1'",
            (model_id, code))
    return True


# ═══════════════════════════════════════════════════════════════════════════
# 同步读取函数 — 供 business 层批量加载使用
# ═══════════════════════════════════════════════════════════════════════════
# Service 层通过以下函数取原始数据，不直接写 SQL。
# 所有 SQL 语句集中在本文件中。

def load_all_model_types() -> list[dict]:
    """读取 ontol_model 全部记录（不含逻辑删除）。"""
    backend = get_driver()
    return backend.fetchall_sync(
        "SELECT * FROM ontol_model WHERE delete_flag='0' "
        "ORDER BY ontol_data_type, id"
    )


def load_all_model_attrs() -> list[dict]:
    """读取 ontol_model_attr 全部记录（不含逻辑删除）— 仅用于本体模板 (attr_mapping='00')。"""
    backend = get_driver()
    return backend.fetchall_sync(
        "SELECT id, name, code, attr_data_type, attr_length, "
        "attr_required, attr_default_value, attr_desc, attr_order, "
        "ontol_model_id, attr_is_system, attr_mapping, attr_format, "
        "\"check\", check_val, check_msg "
        "FROM ontol_model_attr WHERE delete_flag='0' "
        "ORDER BY attr_order, code"
    )


def load_all_domain_attrs() -> list[dict]:
    """读取 ontol_domain_attr 全部记录（不含逻辑删除）— 用于业务领域模板。"""
    backend = get_driver()
    return backend.fetchall_sync(
        "SELECT id, name, code, attr_data_type, attr_length, "
        "attr_required, attr_default_value, attr_desc, attr_order, "
        "domain_model_id, attr_is_system, attr_format, "
        "\"check\", check_val, check_msg "
        "FROM ontol_domain_attr WHERE delete_flag='0' "
        "ORDER BY attr_order, code"
    )


def load_all_feature_models() -> list[dict]:
    """读取 ontol_feature_model 全部记录（不含逻辑删除）— 供行为主体模板缓存使用。"""
    backend = get_driver()
    return backend.fetchall_sync(
        "SELECT * FROM ontol_feature_model WHERE delete_flag='0'"
    )


def load_all_feature_attrs() -> list[dict]:
    """读取 ontol_feature_attr 全部记录（不含逻辑删除）— 供行为主体模板缓存使用。"""
    backend = get_driver()
    return backend.fetchall_sync(
        "SELECT id, name, code, feature_model_id, \"order\", ontol_model_id, "
        "attr_data_type, attr_length, attr_required, attr_default_value, "
        "attr_desc, attr_format, attr_is_system, \"check\", check_val, check_msg "
        "FROM ontol_feature_attr WHERE delete_flag='0' "
        "ORDER BY \"order\", code"
    )


def load_tree_models(
    table: str,
    parent_col: str,
    desc_col: str,
    extra_cols: str = "",
    exclude_relations: bool = False,
) -> list[dict]:
    """读取指定模型表全部记录（供树构建使用）。

    Args:
        table: 模型表名 (ontol_model / ontol_domain_model / ontol_feature_model)
        parent_col: 父级字段名
        desc_col: 描述字段名
        extra_cols: 额外 SELECT 列 (如 ontol_data_type AS type_code)
        exclude_relations: 是否过滤关系类型（code 以 R_ 开头），本体模板下拉框用
    """
    backend = get_driver()
    extra = ", " + extra_cols if extra_cols else ""
    # 过滤关系类型时按 code 前缀 R_ 排除（本体节点用 M_ 前缀，关系用 R_ 前缀）
    where = "delete_flag='0'"
    if exclude_relations:
        where += " AND code NOT LIKE 'R_%'"
    return backend.fetchall_sync(
        f"SELECT id, code, name, {parent_col} AS parent_id{extra}, "
        f"{desc_col} AS desc FROM [{table}] WHERE {where} ORDER BY id"
    )


def load_attrs_by_mapping(attr_mapping: str) -> list[dict]:
    """读取指定 attr_mapping 的属性字段（供树构建使用）。

    输出统一为 {model_id, code}，屏蔽底层表差异。

    Args:
        attr_mapping: '00'=本体模板 (ontol_model_attr) / '01'=领域模板 (ontol_domain_attr) / '02'=行为主体 (ontol_feature_attr)
    """
    backend = get_driver()
    if attr_mapping == "01":
        rows = backend.fetchall_sync(
            "SELECT domain_model_id AS model_id, code FROM ontol_domain_attr "
            "WHERE delete_flag='0'"
        )
    elif attr_mapping == "02":
        rows = backend.fetchall_sync(
            "SELECT feature_model_id AS model_id, code FROM ontol_feature_attr "
            "WHERE delete_flag='0'"
        )
    else:
        rows = backend.fetchall_sync(
            "SELECT ontol_model_id AS model_id, code FROM ontol_model_attr "
            "WHERE delete_flag='0' AND attr_mapping=?",
            (attr_mapping,),
        )
    return rows


def load_all_domain_models() -> list[dict]:
    """读取业务领域模板表 ontol_domain_model 全部记录（不含逻辑删除）。"""
    backend = get_driver()
    return backend.fetchall_sync(
        "SELECT * FROM ontol_domain_model WHERE delete_flag='0' "
        "ORDER BY domain_level, id"
    )


def find_domain_by_code(code: str) -> dict | None:
    """[FEAT] 按业务语义 code 查一条 ontol_domain_model 记录。

    Args:
        code: 业务语义 code（UNIQUE）

    Returns:
        记录 dict，未找到返回 None
    """
    backend = get_driver()
    return backend.fetchone_sync(
        "SELECT * FROM ontol_domain_model WHERE code=? AND delete_flag='0'",
        (code,),
    )


def search_domain_by_synonym(keyword: str) -> dict | None:
    """[FEAT] 按同义词模糊匹配 ontol_domain_model 记录。

    搜索 domain_synonym 字段（逗号分隔的同义词列表），LIKE 模糊匹配。
    匹配到多条时返回第一条。

    Args:
        keyword: 搜索关键词（如 LLM 分类出的实体名或类型名）

    Returns:
        第一条匹配记录 dict，未找到返回 None
    """
    backend = get_driver()
    return backend.fetchone_sync(
        "SELECT * FROM ontol_domain_model "
        "WHERE domain_synonym LIKE ? AND delete_flag='0' "
        "ORDER BY domain_level, id LIMIT 1",
        (f"%{keyword}%",),
    )


def append_domain_synonym(domain_id: str, synonym: str) -> bool:
    """[FEAT] 向 domain 记录追加同义词（不重复追加）。

    Args:
        domain_id: 领域模型 id
        synonym: 要追加的同义词

    Returns:
        True 表示已追加，False 表示已存在无需追加
    """
    backend = get_driver()
    row = backend.fetchone_sync(
        "SELECT domain_synonym FROM ontol_domain_model WHERE id=?",
        (domain_id,),
    )
    if not row:
        return False
    existing = (row["domain_synonym"] or "").strip()
    existing_syns = [s.strip() for s in existing.split(",") if s.strip()]
    if synonym.strip() in existing_syns:
        return False  # 已存在，不重复追加
    new_val = existing + ("," if existing else "") + synonym.strip()
    backend.execute_sync(
        "UPDATE ontol_domain_model SET domain_synonym=? WHERE id=?",
        (new_val, domain_id),
    )
    return True


def insert_domain_model(data: dict) -> str:
    """[FEAT] 新增一条 ontol_domain_model 记录，返回新记录 id。

    Args:
        data: 至少含 name, code；可选 domain_parent_id, domain_level,
              domain_description, domain_synonym, ontol_model_id

    Returns:
        新记录的 id（32位 hex UUID）
    """
    from common.contracts.domain_parent_relation import validate_domain_parent_relation_type

    relation_type = validate_domain_parent_relation_type(
        data.get("domain_parent_relation_type")
    )
    rid = data.get("id") or new_id()
    now = _now()
    backend = get_driver()
    backend.execute_sync(
        "INSERT INTO ontol_domain_model "
        "(id, name, code, domain_parent_id, domain_parent_relation_type, domain_level, domain_description, "
        " domain_synonym, ontol_model_id, create_time, delete_flag, is_system) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,'0','0')",
        (
            rid,
            data.get("name", ""),
            data.get("code", ""),
            data.get("domain_parent_id"),
            relation_type,
            data.get("domain_level", 0),
            data.get("domain_description", ""),
            data.get("domain_synonym", ""),
            data.get("ontol_model_id"),
            now,
        ),
    )
    return rid


def list_domain_attr_codes(domain_id: str) -> set[str]:
    """[FEAT] 获取指定 domain 已有的领域字段 code 集合。

    查询 ontol_domain_attr 专用表（不再使用 ontol_model_attr + attr_mapping 过滤）。

    Args:
        domain_id: ontol_domain_model 的 id

    Returns:
        field code 集合（如 {"code", "name", "desc"}）
    """
    backend = get_driver()
    rows = backend.fetchall_sync(
        "SELECT code FROM ontol_domain_attr "
        "WHERE domain_model_id=? AND delete_flag='0'",
        (domain_id,),
    )
    return {r["code"] for r in rows}
