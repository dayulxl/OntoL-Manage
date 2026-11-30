"""Scene custom-page menu route migration regression tests."""
import sqlite3

from infrastructure.db import sqlite_db


def _insert_menu(conn: sqlite3.Connection, menu_id: str, path: str, is_system: str) -> None:
    conn.execute(
        "INSERT INTO ontol_sys_menu("
        "id,name,path,parent_id,sort_order,icon,menu_type,is_system"
        ") VALUES(?,?,?,?,?,?,?,?)",
        (menu_id, "定制化页面", path, "3", 2, "message-circle", "menu", is_system),
    )


def _insert_role_menu(conn: sqlite3.Connection, link_id: str, role_id: str, menu_id: str) -> None:
    conn.execute(
        "INSERT INTO ontol_sys_role_menu(id,role_id,menu_id,is_system) VALUES(?,?,?,?)",
        (link_id, role_id, menu_id, "0"),
    )


def test_scene_menu_migration_consolidates_legacy_rows_and_role_links(tmp_path):
    original_path = sqlite_db.SYS_DB_PATH
    sqlite_db.SYS_DB_PATH = tmp_path / "ontol_sys.db"
    try:
        sqlite_db._ensure_sys_db()
        conn = sqlite3.connect(sqlite_db.SYS_DB_PATH)
        conn.execute("DELETE FROM ontol_sys_role_menu")
        conn.execute("DELETE FROM ontol_sys_menu WHERE parent_id='3'")
        _insert_menu(conn, "47", "/scene-chat-test", "1")
        _insert_menu(conn, "legacy-menu", "/scene-chat-test", "0")
        _insert_menu(conn, "duplicate-menu", "/scene-chat-custom", "0")
        _insert_role_menu(conn, "role-old", "role-a", "legacy-menu")
        _insert_role_menu(conn, "role-duplicate", "role-b", "duplicate-menu")
        conn.commit()
        conn.close()

        sqlite_db._ensure_sys_db()
        conn = sqlite3.connect(sqlite_db.SYS_DB_PATH)
        active_menus = conn.execute(
            "SELECT id, path FROM ontol_sys_menu "
            "WHERE parent_id='3' AND delete_flag='0' AND path LIKE '/scene-chat%'"
        ).fetchall()
        active_role_links = conn.execute(
            "SELECT role_id, menu_id FROM ontol_sys_role_menu "
            "WHERE delete_flag='0' AND role_id IN ('role-a', 'role-b')"
        ).fetchall()
        conn.close()

        assert active_menus == [("47", "/scene-chat-custom")]
        assert set(active_role_links) == {("role-a", "47"), ("role-b", "47")}
    finally:
        sqlite_db.SYS_DB_PATH = original_path
