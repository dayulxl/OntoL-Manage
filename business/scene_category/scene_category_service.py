"""场景分类及场景分配的业务规则。"""

from __future__ import annotations

from business.tool.uuid_gen import new_id
from infrastructure.db.db_driver import get_driver


def _active_category(category_id: str) -> dict | None:
    rows = get_driver().fetchall_sync(
        "SELECT * FROM ontol_scene_category WHERE id=? AND delete_flag='0'", (category_id,)
    )
    return rows[0] if rows else None


def list_category_tree() -> list[dict]:
    """返回可直接供左侧树渲染的分类扁平列表及每类已分配场景数。"""
    return get_driver().fetchall_sync(
        """SELECT c.*, COUNT(DISTINCT s.id) AS scene_count
           FROM ontol_scene_category c
           LEFT JOIN ontol_scene_category_assignment a
             ON a.category_id=c.id AND a.delete_flag='0'
           LEFT JOIN ontol_model_scene s
             ON s.id=a.scene_id AND s.delete_flag='0'
           WHERE c.delete_flag='0'
           GROUP BY c.id
           ORDER BY c.sort_order ASC, c.create_time ASC"""
    )


def create_category(data: dict) -> dict:
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("分类名称不能为空")
    parent_id = str(data.get("parent_id") or "").strip()
    if parent_id and not _active_category(parent_id):
        raise ValueError("父分类不存在或已删除")
    category_id = new_id()
    get_driver().execute_sync(
        """INSERT INTO ontol_scene_category
           (id, name, code, parent_id, sort_order, category_desc)
           VALUES (?,?,?,?,?,?)""",
        (
            category_id, name, str(data.get("code") or "").strip(), parent_id,
            int(data.get("sort_order") or 0), str(data.get("category_desc") or "").strip(),
        ),
    )
    return _active_category(category_id) or {"id": category_id, "name": name}


def update_category(category_id: str, data: dict) -> dict:
    category = _active_category(category_id)
    if not category:
        raise ValueError("场景分类不存在或已删除")
    updates: list[str] = []
    params: list[object] = []
    for field in ("name", "code", "category_desc"):
        if field in data:
            value = str(data[field] or "").strip()
            if field == "name" and not value:
                raise ValueError("分类名称不能为空")
            updates.append(f"{field}=?")
            params.append(value)
    if "sort_order" in data:
        updates.append("sort_order=?")
        params.append(int(data["sort_order"] or 0))
    if "parent_id" in data:
        parent_id = str(data["parent_id"] or "").strip()
        if parent_id == category_id:
            raise ValueError("分类不能指定自己为父级")
        if parent_id and not _active_category(parent_id):
            raise ValueError("父分类不存在或已删除")
        # 沿父链向上检查，避免把分类移动到自己的子树中形成环。
        cursor = parent_id
        while cursor:
            if cursor == category_id:
                raise ValueError("不能将分类移动到自己的子分类下")
            parent = _active_category(cursor)
            cursor = str(parent.get("parent_id") or "") if parent else ""
        updates.append("parent_id=?")
        params.append(parent_id)
    if updates:
        updates.append("update_time=datetime('now')")
        params.append(category_id)
        get_driver().execute_sync(
            f"UPDATE ontol_scene_category SET {', '.join(updates)} WHERE id=?", tuple(params)
        )
    return _active_category(category_id) or category


def delete_category(category_id: str) -> None:
    if not _active_category(category_id):
        raise ValueError("场景分类不存在或已删除")
    children = get_driver().fetchall_sync(
        "SELECT id FROM ontol_scene_category WHERE parent_id=? AND delete_flag='0' LIMIT 1", (category_id,)
    )
    if children:
        raise ValueError("请先删除或迁移该分类下的子分类")
    get_driver().execute_transaction_sync([
        (
            "UPDATE ontol_scene_category_assignment SET delete_flag='1', update_time=datetime('now') "
            "WHERE category_id=? AND delete_flag='0'",
            (category_id,),
        ),
        (
            "UPDATE ontol_scene_category SET delete_flag='1', update_time=datetime('now') WHERE id=?",
            (category_id,),
        ),
    ])


def get_scene_category_ids(scene_id: str) -> list[str]:
    if not _scene_exists(scene_id):
        raise ValueError("场景不存在或已删除")
    rows = get_driver().fetchall_sync(
        """SELECT a.category_id FROM ontol_scene_category_assignment a
           JOIN ontol_scene_category c ON c.id=a.category_id AND c.delete_flag='0'
           WHERE a.scene_id=? AND a.delete_flag='0' ORDER BY a.create_time""",
        (scene_id,),
    )
    return [row["category_id"] for row in rows]


def replace_scene_categories(scene_id: str, category_ids: list[str]) -> list[str]:
    if not _scene_exists(scene_id):
        raise ValueError("场景不存在或已删除")
    category_ids = list(dict.fromkeys(str(item).strip() for item in category_ids if str(item).strip()))
    if category_ids:
        marks = ",".join("?" for _ in category_ids)
        valid = get_driver().fetchall_sync(
            f"SELECT id FROM ontol_scene_category WHERE id IN ({marks}) AND delete_flag='0'", tuple(category_ids)
        )
        if len(valid) != len(category_ids):
            raise ValueError("包含不存在或已删除的场景分类")
    driver = get_driver()
    existing_rows = driver.fetchall_sync(
        "SELECT id, category_id FROM ontol_scene_category_assignment WHERE scene_id=?", (scene_id,)
    )
    existing_ids = {row["category_id"]: row["id"] for row in existing_rows}
    statements: list[tuple[str, tuple]] = [(
        "UPDATE ontol_scene_category_assignment SET delete_flag='1', update_time=datetime('now') "
        "WHERE scene_id=? AND delete_flag='0'", (scene_id,),
    )]
    for category_id in category_ids:
        if category_id in existing_ids:
            statements.append((
                "UPDATE ontol_scene_category_assignment SET delete_flag='0', update_time=datetime('now') WHERE id=?",
                (existing_ids[category_id],),
            ))
        else:
            statements.append((
                "INSERT INTO ontol_scene_category_assignment (id, scene_id, category_id) VALUES (?,?,?)",
                (new_id(), scene_id, category_id),
            ))
    driver.execute_transaction_sync(statements)
    return category_ids


def soft_delete_scene_with_categories(scene_id: str) -> None:
    """软删除场景及其分类分配，避免保留活动的悬挂关联。"""
    get_driver().execute_transaction_sync([
        ("UPDATE ontol_model_scene SET delete_flag='1' WHERE id=?", (scene_id,)),
        (
            "UPDATE ontol_scene_category_assignment SET delete_flag='1', update_time=datetime('now') "
            "WHERE scene_id=? AND delete_flag='0'",
            (scene_id,),
        ),
    ])


def hard_delete_scene_with_categories(scene_id: str) -> None:
    """物理删除场景时一并移除分类分配，保持原删除接口的数据一致性。"""
    get_driver().execute_transaction_sync([
        ("DELETE FROM ontol_scene_category_assignment WHERE scene_id=?", (scene_id,)),
        ("DELETE FROM ontol_model_scene WHERE id=?", (scene_id,)),
    ])


def _scene_exists(scene_id: str) -> bool:
    rows = get_driver().fetchall_sync(
        "SELECT id FROM ontol_model_scene WHERE id=? AND delete_flag='0'", (scene_id,)
    )
    return bool(rows)
