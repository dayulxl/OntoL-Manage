"""场景数据访问层 — 场景表与场景↔实体（图节点）关联表。

本层只负责 SQL 执行与结果解析，不含业务判断：

    表                          用途
    ontol_model_scene           场景主表（名称/编码/描述/启动状态）
    ontol_scene_node            场景↔图节点关联（第 1 步「选择实体」的落库位置，
                                同时被第 2 步「配置场景」的推演节点范围复用）

调用链：gateway/routes → business/scene_catalog → infrastructure/db/scene_repo
"""

from business.tool.uuid_gen import new_id
from infrastructure.db.db_driver import get_driver


def scene_exists(scene_id: str) -> bool:
    """判断场景是否存在且未删除。

    参数:
        scene_id: 场景主键 ID。

    返回:
        存在且 delete_flag='0' 返回 True，否则 False。
    """
    rows = get_driver().fetchall_sync(
        "SELECT id FROM ontol_model_scene WHERE id=? AND delete_flag='0'",
        (scene_id,),
    )
    return bool(rows)


def list_scene_entity_ids(scene_id: str) -> list[str]:
    """读取场景已选实体（图节点 snowflake_id）列表。

    参数:
        scene_id: 场景主键 ID。

    返回:
        节点 ID 字符串列表（按插入顺序），无数据返回空列表。
    """
    rows = get_driver().fetchall_sync(
        "SELECT node_id FROM ontol_scene_node WHERE scene_id=? AND delete_flag='0' ORDER BY rowid",
        (scene_id,),
    )
    # 逐行取出 node_id 并统一转字符串 — snowflake_id 超出 JS 安全整数范围，全链路按字符串流转
    return [str(row["node_id"]) for row in rows]


def replace_scene_entity_ids(scene_id: str, entity_ids: list[str]) -> None:
    """原子替换场景的已选实体集合（先清空再写入）。

    设计说明：与 /scenes/{id}/runtime-config 的写入口径一致，
    保证「选择实体」与「推演节点范围」操作同一份关联数据不产生残留。

    参数:
        scene_id: 场景主键 ID。
        entity_ids: 去重后的图节点 snowflake_id 字符串列表。
    """
    driver = get_driver()
    driver.execute_sync("DELETE FROM ontol_scene_node WHERE scene_id=?", (scene_id,))
    # 逐条写入关联行 — 主键由统一 ID 生成器提供
    for entity_id in entity_ids:
        driver.execute_sync(
            "INSERT INTO ontol_scene_node (id, scene_id, node_id) VALUES (?,?,?)",
            (new_id(), scene_id, entity_id),
        )


def count_scene_entities(scene_id: str) -> int:
    """统计场景已选实体数量。

    参数:
        scene_id: 场景主键 ID。

    返回:
        关联行数。
    """
    rows = get_driver().fetchall_sync(
        "SELECT COUNT(*) AS cnt FROM ontol_scene_node WHERE scene_id=? AND delete_flag='0'",
        (scene_id,),
    )
    return int(rows[0]["cnt"]) if rows else 0


def _scene_filters(keyword: str, category_id: str) -> tuple[list[str], list[object]]:
    """构建场景列表和计数查询共用的过滤条件。"""
    conditions: list[str] = ["s.delete_flag='0'"]
    params: list[object] = []
    if keyword:
        conditions.append("(s.name LIKE ? OR s.scene_desc LIKE ? OR s.code LIKE ?)")
        params.extend([f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"])
    if category_id:
        conditions.append("EXISTS (SELECT 1 FROM ontol_scene_category_assignment ca "
                          "JOIN ontol_scene_category cc ON cc.id=ca.category_id AND cc.delete_flag='0' "
                          "WHERE ca.scene_id=s.id AND ca.category_id=? AND ca.delete_flag='0')")
        params.append(category_id)
    return conditions, params


def _scene_select_columns() -> str:
    """返回场景列表所需的聚合字段，避免列表页产生 N+1 查询。"""
    return (
        "s.*, (SELECT COUNT(*) FROM ontol_scene_node n "
        "WHERE n.scene_id = s.id AND n.delete_flag = '0') AS entity_count, "
        "COALESCE((SELECT GROUP_CONCAT(c.name, ' / ') FROM ontol_scene_category_assignment a "
        "JOIN ontol_scene_category c ON c.id=a.category_id AND c.delete_flag='0' "
        "WHERE a.scene_id=s.id AND a.delete_flag='0'), '') AS category_names, "
        "COALESCE((SELECT GROUP_CONCAT(a.category_id, ',') FROM ontol_scene_category_assignment a "
        "JOIN ontol_scene_category c ON c.id=a.category_id AND c.delete_flag='0' "
        "WHERE a.scene_id=s.id AND a.delete_flag='0'), '') AS category_ids"
    )


def list_scenes(keyword: str = "", category_id: str = "") -> list[dict]:
    """列出场景，附带已选实体数 entity_count。

    参数:
        keyword: 名称/描述模糊检索词，空串不过滤。

    返回:
        场景行列表（按创建时间倒序），每行含 entity_count。
    """
    # 附带已选实体数 — 相关子查询一次取回，列表页无需 N+1 请求
    driver = get_driver()
    conditions, params = _scene_filters(keyword, category_id)
    return driver.fetchall_sync(
        f"SELECT {_scene_select_columns()} FROM ontol_model_scene s "
        f"WHERE {' AND '.join(conditions)} ORDER BY s.create_time DESC", tuple(params)
    )


def list_scenes_page(keyword: str = "", category_id: str = "", page: int = 1,
                     page_size: int = 50) -> dict:
    """按页列出场景；调用方负责校验页码和页大小。"""
    conditions, params = _scene_filters(keyword, category_id)
    where_clause = " AND ".join(conditions)
    driver = get_driver()
    total_rows = driver.fetchall_sync(
        f"SELECT COUNT(*) AS total FROM ontol_model_scene s WHERE {where_clause}", tuple(params)
    )
    total = int(total_rows[0]["total"]) if total_rows else 0
    offset = (page - 1) * page_size
    rows = driver.fetchall_sync(
        f"SELECT {_scene_select_columns()} FROM ontol_model_scene s "
        f"WHERE {where_clause} ORDER BY s.create_time DESC LIMIT ? OFFSET ?",
        tuple(params) + (page_size, offset),
    )
    return {"rows": rows, "total": total, "page": page, "page_size": page_size}
