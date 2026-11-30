"""LLM 配置数据访问层。"""
import sqlite3

from config.settings import get_db_path
from infrastructure.db.sqlite_crud import SqliteCrud

_repo = SqliteCrud("ontol_llm_config", pk="id", soft_delete=True)


def list_configs(type_config_id: str = "") -> list[dict]:
    if type_config_id:
        return _repo.list_rows(where={"llm_type_config_id": type_config_id},
                               order_by="create_time")
    return _repo.list_rows(order_by="create_time")


def get_config(config_id: str) -> dict | None:
    return _repo.get_by_id(config_id)


def create_config(data: dict) -> dict:
    return _write_config(data)


def update_config(config_id: str, data: dict) -> dict | None:
    return _write_config(data, config_id)


def delete_config(config_id: str, soft: bool = True) -> bool:
    return _repo.delete(config_id, soft=soft)


def _write_config(data: dict, config_id: str | None = None) -> dict | None:
    """保存模型配置；设为预设时，在同一事务中取消其他模型的预设状态。"""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            if data.get("is_default") == "1":
                exclusion = " AND id<>?" if config_id else ""
                params = (config_id,) if config_id else ()
                conn.execute(
                    "UPDATE ontol_llm_config SET is_default='0' "
                    "WHERE delete_flag='0' AND is_default='1'" + exclusion,
                    params,
                )

            if config_id is None:
                columns = list(data)
                placeholders = ", ".join("?" for _ in columns)
                conn.execute(
                    f"INSERT INTO ontol_llm_config ({', '.join(columns)}) VALUES ({placeholders})",
                    tuple(data[column] for column in columns),
                )
                config_id = data["id"]
            elif data:
                assignments = ", ".join(f"{column}=?" for column in data)
                conn.execute(
                    f"UPDATE ontol_llm_config SET {assignments} WHERE id=?",
                    tuple(data[column] for column in data) + (config_id,),
                )

            row = conn.execute(
                "SELECT * FROM ontol_llm_config WHERE id=? AND delete_flag='0'", (config_id,)
            ).fetchone()
            return dict(row) if row else None
    finally:
        conn.close()
