"""MCP 服务管理的数据访问层。"""

from __future__ import annotations

from typing import Any

from infrastructure.db.db_driver import get_driver


def _one(sql: str, params: tuple = ()) -> dict[str, Any] | None:
    return get_driver().fetchone_sync(sql, params)


def _many(sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    return get_driver().fetchall_sync(sql, params)


def _write(sql: str, params: tuple = ()) -> Any:
    return get_driver().execute_sync(sql, params)


def list_servers() -> list[dict[str, Any]]:
    return _many(
        """SELECT s.*, COUNT(t.id) AS tool_count,
              SUM(CASE WHEN t.enabled=1 THEN 1 ELSE 0 END) AS enabled_tool_count
           FROM ontol_mcp_server s
           LEFT JOIN ontol_mcp_tool t ON t.server_id=s.id
           WHERE s.status != 'deleted'
           GROUP BY s.id ORDER BY s.updated_at DESC, s.name"""
    )


def list_enabled_servers() -> list[dict[str, Any]]:
    return _many("SELECT * FROM ontol_mcp_server WHERE enabled=1 AND status != 'deleted' ORDER BY name")


def list_managed_servers() -> list[dict[str, Any]]:
    return _many("SELECT * FROM ontol_mcp_server WHERE status != 'deleted' ORDER BY name")


def get_server(server_id: str) -> dict[str, Any] | None:
    return _one("SELECT * FROM ontol_mcp_server WHERE id=?", (server_id,))


def get_server_by_name(name: str) -> dict[str, Any] | None:
    return _one("SELECT * FROM ontol_mcp_server WHERE name=?", (name,))


def create_server(data: dict[str, Any]) -> None:
    columns = ", ".join(data)
    placeholders = ", ".join("?" for _ in data)
    _write(f"INSERT INTO ontol_mcp_server ({columns}) VALUES ({placeholders})", tuple(data.values()))


def update_server(server_id: str, data: dict[str, Any]) -> None:
    if not data:
        return
    sets = ", ".join(f"{column}=?" for column in data)
    _write(
        f"UPDATE ontol_mcp_server SET {sets}, updated_at=datetime('now') WHERE id=?",
        tuple(data.values()) + (server_id,),
    )


def delete_server(server_id: str) -> None:
    """兼容旧调用；MCP 服务必须保留审计，实际使用 archive_server。"""
    archive_server(server_id)


def archive_server(server_id: str, actor_id: str = "") -> None:
    get_driver().execute_transaction_sync(
        [
            ("UPDATE ontol_mcp_tool SET enabled=0, updated_at=datetime('now') WHERE server_id=?", (server_id,)),
            (
                "UPDATE ontol_mcp_server SET enabled=0, status='deleted', "
                "deleted_at=datetime('now'), deleted_by=?, updated_at=datetime('now') WHERE id=?",
                (actor_id, server_id),
            ),
        ]
    )


def restore_server(server_id: str, data: dict[str, Any]) -> None:
    sets = ", ".join(f"{column}=?" for column in data if column != "id")
    values = tuple(value for column, value in data.items() if column != "id")
    _write(f"UPDATE ontol_mcp_server SET {sets}, updated_at=datetime('now') WHERE id=?", values + (server_id,))


def list_tools(server_id: str) -> list[dict[str, Any]]:
    return _many("SELECT * FROM ontol_mcp_tool WHERE server_id=? ORDER BY name", (server_id,))


def count_tools(server_id: str) -> int:
    row = _one("SELECT COUNT(*) AS total FROM ontol_mcp_tool WHERE server_id=?", (server_id,))
    return int((row or {}).get("total", 0))


def replace_tools(server_id: str, tools: list[dict[str, Any]]) -> None:
    statements: list[tuple[str, tuple]] = [("DELETE FROM ontol_mcp_tool WHERE server_id=?", (server_id,))]
    for tool in tools:
        statements.append(
            (
                """INSERT INTO ontol_mcp_tool
               (id,server_id,name,description,input_schema_json,annotations_json,enabled,discovered_at,updated_at)
               VALUES (?,?,?,?,?,?,?,datetime('now'),datetime('now'))""",
                (
                    tool["id"],
                    server_id,
                    tool["name"],
                    tool["description"],
                    tool["input_schema_json"],
                    tool["annotations_json"],
                    tool["enabled"],
                ),
            )
        )
    get_driver().execute_transaction_sync(statements)


def set_tool_enabled(server_id: str, tool_id: str, enabled: bool) -> bool:
    _write(
        "UPDATE ontol_mcp_tool SET enabled=?, updated_at=datetime('now') WHERE id=? AND server_id=?",
        (int(enabled), tool_id, server_id),
    )
    return _one("SELECT id FROM ontol_mcp_tool WHERE id=? AND server_id=?", (tool_id, server_id)) is not None


def list_enabled_tool_names(server_id: str) -> list[str]:
    return [
        str(row["name"])
        for row in _many("SELECT name FROM ontol_mcp_tool WHERE server_id=? AND enabled=1", (server_id,))
    ]


def add_audit(data: dict[str, Any]) -> None:
    columns = ", ".join(data)
    placeholders = ", ".join("?" for _ in data)
    _write(f"INSERT INTO ontol_mcp_audit_log ({columns}) VALUES ({placeholders})", tuple(data.values()))


def list_audit(server_id: str, limit: int = 100) -> list[dict[str, Any]]:
    return _many(
        "SELECT * FROM ontol_mcp_audit_log WHERE server_id=? ORDER BY create_time DESC LIMIT ?",
        (server_id, limit),
    )


def summary() -> dict[str, int]:
    row = (
        _one(
            """SELECT COUNT(*) AS total_servers,
              SUM(CASE WHEN enabled=1 THEN 1 ELSE 0 END) AS enabled_servers,
              SUM(CASE WHEN status='healthy' THEN 1 ELSE 0 END) AS healthy_servers
           FROM ontol_mcp_server WHERE status != 'deleted'"""
        )
        or {}
    )
    tools = (
        _one(
            "SELECT COUNT(*) AS total_tools, "
            "SUM(CASE WHEN enabled=1 THEN 1 ELSE 0 END) AS enabled_tools "
            "FROM ontol_mcp_tool"
        )
        or {}
    )
    return {
        "total_servers": int(row.get("total_servers") or 0),
        "enabled_servers": int(row.get("enabled_servers") or 0),
        "healthy_servers": int(row.get("healthy_servers") or 0),
        "total_tools": int(tools.get("total_tools") or 0),
        "enabled_tools": int(tools.get("enabled_tools") or 0),
    }
