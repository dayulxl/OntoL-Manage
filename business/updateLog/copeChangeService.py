"""
副本调整 — 更新记录服务
-----------------------
纯业务编排：组装数据 → 写 SQLite。
"""

from business.tool.uuid_gen import new_id
from business.tool.dateUtils import DateUtils
from infrastructure.db.sqlite_db import get_sqlite_conn


async def insert_cope_change(
    name: str,
    cope_id: str,
    cope_name: str,
    change_type: str = "01",
    description: str = "",
    details: list[dict] | None = None,
    create_user: str = "",
) -> str:
    """插入一条副本调整记录（主表 + 明细）。

    Args:
        name:        变更批次名称
        cope_id:     关联副本 ID → ontol_cope_config.id
        cope_name:   副本名称（冗余）
        change_type: 变更类型：00=新增 01=修改 02=删除
        description: 变更说明
        details:     明细列表 [{node_sf, node_name, field_name, old_value, new_value, change_kind}, ...]
        create_user: 创建人

    Returns:
        主表记录 ID (log_id)
    """
    conn = get_sqlite_conn()
    now = DateUtils.now()
    log_id = new_id()

    # 主表
    await conn.execute(
        "INSERT INTO ontol_cope_change_log(id, name, cope_id, cope_name, change_type, description, create_time, create_user) "
        "VALUES($1,$2,$3,$4,$5,$6,$7,$8)",
        log_id, name, cope_id, cope_name, change_type, description, now, create_user,
    )

    # 明细
    if details:
        for i, d in enumerate(details):
            detail_id = new_id()
            await conn.execute(
                "INSERT INTO ontol_cope_change_detail(id, log_id, node_sf, node_name, field_name, old_value, new_value, change_kind, sort_order, create_time) "
                "VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)",
                detail_id, log_id,
                d.get("node_sf", ""), d.get("node_name", ""),
                d.get("field_name", ""),
                d.get("old_value", ""), d.get("new_value", ""),
                d.get("change_kind", "modified"), i,
                now,
            )

    return log_id
