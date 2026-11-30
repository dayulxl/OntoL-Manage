"""
沙盘推演/副本 — 数据访问层 (ontol_situation_cope_config + ontol_situation_cope_version_relation)
------------------------------------------------------------------------
纯 SQL 执行 + Row→dict 返回，不做业务判断。
"""
from typing import Optional

from business.dynamic_constant.source_data_status_const import COPE_STATUS_DEFAULT
from infrastructure.db.db_driver import get_driver


# ═══════════════════════════════════════════════════════════════════
# ontol_situation_cope_config
# ═══════════════════════════════════════════════════════════════════

def insert_cope_config(cope_id: str, name: str, cope_version_status: str = COPE_STATUS_DEFAULT,
                       description: str = "", confidence: float = 0, cope_mode: str = "00", max_depth: int = 10,
                       precondition: str = "", weight_mode: str = "highest") -> None:
    """新增副本配置记录。

    Args:
        cope_id: 副本 ID
        name: 副本名称
        cope_version_status: 状态编码
        description: 描述
        confidence: 置信度阈值
        cope_mode: 推演模式
        max_depth: 推理最高深度
        precondition: 前置条件（前置属性 DSL，与推理机节点 precondition 同语义）
        weight_mode: 权重模式 highest / lowest（01 最优模式用）
    """
    backend = get_driver()
    backend.execute_sync(
        "INSERT INTO ontol_situation_cope_config (id, name, code, cope_version_status, cope_mode, max_depth, description, "
        "confidence, precondition, weight_mode, create_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))",
        (cope_id, name, cope_id, cope_version_status, cope_mode, max_depth, description, confidence, precondition, weight_mode),
    )


# ═══════════════════════════════════════════════════════════════════
# ontol_situation_cope_version_relation
# ═══════════════════════════════════════════════════════════════════

def delete_cope_relation_physical(ontol_situation_cope_config_id: str) -> int:
    """[FEAT] 物理删除副本的初始节点关系（DELETE，非软删除）。

    Args:
        ontol_situation_cope_config_id: 副本配置 ID

    Returns:
        删除的行数

    Raises:
        ValueError: ontol_situation_cope_config_id 为空时抛出
    """
    if not ontol_situation_cope_config_id:
        raise ValueError("副本ID不能为空，无法删除初始节点关系")
    backend = get_driver()
    backend.execute_sync(
        "DELETE FROM ontol_situation_cope_version_relation WHERE ontol_situation_cope_config_id=?",
        (ontol_situation_cope_config_id,),
    )
    return 0


def insert_cope_relation(ontol_situation_cope_config_id: str, init_note_id: str, init_note_name: str, target_note_id: str = "", target_note_name: str = "", init_rel_id: str = "", init_rel_name: str = "") -> None:
    """新增副本的初始节点关系（INSERT，非 REPLACE）。"""
    from business.tool.uuid_gen import new_id
    backend = get_driver()
    backend.execute_sync(
        "INSERT INTO ontol_situation_cope_version_relation "
        "(id, ontol_situation_cope_config_id, init_note_id, init_note_name, target_note_id, target_note_name, init_rel_id, init_rel_name, create_time) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))",
        (new_id(), ontol_situation_cope_config_id, init_note_id, init_note_name, target_note_id, target_note_name, init_rel_id, init_rel_name),
    )


def upsert_cope_relation(ontol_situation_cope_config_id: str, init_note_id: str, init_note_name: str, target_note_id: str = "", target_note_name: str = "", init_rel_id: str = "", init_rel_name: str = "") -> None:
    """写入/更新副本的初始节点关系（INSERT OR REPLACE）— 前端编辑弹窗保存用。"""
    backend = get_driver()
    backend.execute_sync(
        "INSERT OR REPLACE INTO ontol_situation_cope_version_relation "
        "(id, ontol_situation_cope_config_id, init_note_id, init_note_name, target_note_id, target_note_name, init_rel_id, init_rel_name, update_time) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))",
        (ontol_situation_cope_config_id, ontol_situation_cope_config_id, init_note_id, init_note_name, target_note_id, target_note_name, init_rel_id, init_rel_name),
    )


def select_cope_relation(ontol_situation_cope_config_id: str) -> Optional[dict]:
    """查询副本的初始节点关系，不存在返回 None。"""
    backend = get_driver()
    return backend.fetchone_sync(
        "SELECT ontol_situation_cope_config_id, init_note_id, init_note_name, target_note_id, target_note_name, init_rel_id, init_rel_name "
        "FROM ontol_situation_cope_version_relation "
        "WHERE ontol_situation_cope_config_id=? AND delete_flag='0'",
        (ontol_situation_cope_config_id,),
    )




# ═══════════════════════════════════════════════════════════════════
# ontol_chat_situation_cope_version_relation (对话-副本绑定)
# ═══════════════════════════════════════════════════════════════════

def select_chat_cope_binding(chat_id: str) -> Optional[str]:
    """查询对话绑定的副本 ID，无绑定返回 None。"""
    backend = get_driver()
    row = backend.fetchone_sync(
        "SELECT cope_version_id FROM ontol_chat_situation_cope_version_relation "
        "WHERE chat_id=? AND delete_flag='0' LIMIT 1",
        (chat_id,),
    )
    return row["cope_version_id"] if row else None


# ═══════════════════════════════════════════════════════════════════
# 查询列表（供路由层调用，不含业务逻辑）
# ═══════════════════════════════════════════════════════════════════

def list_cope_configs() -> list[dict]:
    """查询 ontol_situation_cope_config 全部未删记录，JOIN 初始节点（GROUP BY 去重）。"""
    backend = get_driver()
    return backend.fetchall_sync(
        "SELECT c.*, r.init_note_id, r.init_note_name, r.target_note_id, r.target_note_name, r.init_rel_id, r.init_rel_name "
        "FROM ontol_situation_cope_config c "
        "LEFT JOIN (SELECT ontol_situation_cope_config_id, init_note_id, init_note_name, target_note_id, target_note_name, init_rel_id, init_rel_name "
        "           FROM ontol_situation_cope_version_relation WHERE delete_flag='0' "
        "           GROUP BY ontol_situation_cope_config_id) r "
        "ON c.id = r.ontol_situation_cope_config_id "
        "WHERE c.delete_flag='0' ORDER BY c.create_time DESC"
    )


def get_cope_config(cope_id: str) -> Optional[dict]:
    """查询单条副本配置 + 初始节点。"""
    backend = get_driver()
    return backend.fetchone_sync(
        "SELECT c.*, r.init_note_id, r.init_note_name, r.target_note_id, r.target_note_name, r.init_rel_id, r.init_rel_name "
        "FROM ontol_situation_cope_config c "
        "LEFT JOIN ontol_situation_cope_version_relation r ON c.id = r.ontol_situation_cope_config_id AND r.delete_flag='0' "
        "WHERE c.id=? AND c.delete_flag='0'",
        (cope_id,),
    )


def update_cope_config(cope_id: str, data: dict) -> bool:
    """更新副本配置（仅更新传入的非 None 字段）。"""
    allowed = {"name", "cope_version_status", "cope_mode", "max_depth", "description", "confidence", "precondition", "weight_mode"}
    updates = {k: v for k, v in data.items() if k in allowed and v is not None}
    if not updates:
        return True
    backend = get_driver()
    sets = ", ".join(f"{k}=?" for k in updates)
    values = list(updates.values())
    values.append(cope_id)
    backend.execute_sync(
        f"UPDATE ontol_situation_cope_config SET {sets}, update_time=datetime('now') WHERE id=? AND delete_flag='0'",
        tuple(values),
    )
    return True


def delete_cope_config_physical(cope_id: str) -> dict:
    """物理删除副本配置 + 关联表记录。返回删除计数。"""
    backend = get_driver()
    backend.execute_sync("DELETE FROM ontol_situation_cope_config WHERE id=?", (cope_id,))
    backend.execute_sync(
        "DELETE FROM ontol_situation_cope_version_relation WHERE ontol_situation_cope_config_id=?",
        (cope_id,),
    )
    return {"config_deleted": 0, "relation_deleted": 0}


def insert_chat_cope_binding(relation_id: str, chat_id: str, cope_id: str) -> None:
    """写入对话-副本绑定记录。"""
    backend = get_driver()
    backend.execute_sync(
        "INSERT INTO ontol_chat_situation_cope_version_relation (id, chat_id, cope_version_id, "
        "create_time) VALUES (?, ?, ?, datetime('now'))",
        (relation_id, chat_id, cope_id),
    )


def delete_chat_cope_binding_by_chat(chat_id: str) -> None:
    """软删除指定对话的所有副本绑定记录（按 chat_id）。"""
    backend = get_driver()
    backend.execute_sync(
        "UPDATE ontol_chat_situation_cope_version_relation SET delete_flag='1', update_time=datetime('now') WHERE chat_id=? AND delete_flag='0'",
        (chat_id,),
    )
