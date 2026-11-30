"""
SQLite 种子数据 & 建表
---------------------
建表语句（CREATE TABLE）+ 种子数据（seed_default_data）。

接口兼容 BaseRepository 风格，参数占位符自动转为 ?。

⚠️ 表结构权威来源为 DB_SCHEMA.md（全系统唯一表目录）。
   本文件是 DDL 执行层 — 表结构有变更时，必须同步更新 DB_SCHEMA.md。
   对照关系：DB_SCHEMA.md §二（字段定义） ↔ 本文件 CREATE TABLE（DDL 实现）。
"""
import asyncio
import logging
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

from config.settings import get_db_path, get_settings
DB_PATH = Path(get_db_path())
SYS_DB_PATH = Path(get_settings().sqlite_sys_db_path)


def _ensure_sys_db():
    """确保 ontol_sys.db 存在并建好系统表（直接建表，不依赖 ontol.db）。"""
    import os
    sys_p = Path(str(SYS_DB_PATH))
    sys_p.parent.mkdir(parents=True, exist_ok=True)
    sys_conn = sqlite3.connect(str(sys_p))
    sys_conn.execute("PRAGMA journal_mode=WAL")
    sys_conn.execute("PRAGMA encoding='UTF-8'")

    # RBAC 14 张系统表 — 直接在 ontol_sys.db 创建
    _SYS_DDL = [
        """CREATE TABLE IF NOT EXISTS ontol_sys_dept (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            parent_id TEXT NOT NULL DEFAULT '0',
            dept_level INTEGER NOT NULL DEFAULT 1,
            leader TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT '1',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            is_system TEXT NOT NULL DEFAULT '0'
        )""",
        """CREATE TABLE IF NOT EXISTS ontol_sys_login_log (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            user_id TEXT NOT NULL DEFAULT '',
            username TEXT NOT NULL DEFAULT '',
            login_time TEXT NOT NULL DEFAULT (datetime('now')),
            login_ip TEXT NOT NULL DEFAULT '',
            login_location TEXT NOT NULL DEFAULT '',
            browser TEXT NOT NULL DEFAULT '',
            os TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT '1',
            msg TEXT NOT NULL DEFAULT '',
            user_agent TEXT NOT NULL DEFAULT '',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            is_system TEXT NOT NULL DEFAULT '0'
        )""",
        """CREATE TABLE IF NOT EXISTS ontol_sys_menu (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            path TEXT NOT NULL DEFAULT '',
            parent_id TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0,
            icon TEXT NOT NULL DEFAULT '',
            menu_type TEXT NOT NULL DEFAULT '',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            is_system TEXT NOT NULL DEFAULT '0'
        )""",
        """CREATE TABLE IF NOT EXISTS ontol_sys_oper_log (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            operator_id TEXT NOT NULL DEFAULT '',
            operator_name TEXT NOT NULL DEFAULT '',
            module TEXT NOT NULL DEFAULT '',
            operation_type TEXT NOT NULL DEFAULT '',
            request_method TEXT NOT NULL DEFAULT '',
            request_url TEXT NOT NULL DEFAULT '',
            request_params TEXT NOT NULL DEFAULT '',
            response_result TEXT NOT NULL DEFAULT '',
            cost_time INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT '1',
            error_msg TEXT NOT NULL DEFAULT '',
            operate_time TEXT NOT NULL DEFAULT (datetime('now')),
            operate_ip TEXT NOT NULL DEFAULT '',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            is_system TEXT NOT NULL DEFAULT '0'
        )""",
        """CREATE TABLE IF NOT EXISTS ontol_sys_permission (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            perm_type TEXT NOT NULL DEFAULT '',
            module TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            is_system TEXT NOT NULL DEFAULT '0'
        )""",
        """CREATE TABLE IF NOT EXISTS ontol_sys_role (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT '1',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            is_system TEXT NOT NULL DEFAULT '0'
        )""",
        """CREATE TABLE IF NOT EXISTS ontol_sys_role_group (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            role_ids TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT '1',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            is_system TEXT NOT NULL DEFAULT '0'
        )""",
        """CREATE TABLE IF NOT EXISTS ontol_sys_role_group_relation (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            role_group_id TEXT NOT NULL DEFAULT '',
            role_id TEXT NOT NULL DEFAULT '',
            create_time TEXT NOT NULL DEFAULT '',
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '',
            is_system TEXT NOT NULL DEFAULT ''
        )""",
        """CREATE TABLE IF NOT EXISTS ontol_sys_role_menu (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            role_id TEXT NOT NULL DEFAULT '',
            menu_id TEXT NOT NULL DEFAULT '',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            is_system TEXT NOT NULL DEFAULT '0'
        )""",
        """CREATE TABLE IF NOT EXISTS ontol_sys_role_permission (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            role_id TEXT NOT NULL DEFAULT '',
            permission_id TEXT NOT NULL DEFAULT '',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            is_system TEXT NOT NULL DEFAULT '0'
        )""",
        """CREATE TABLE IF NOT EXISTS ontol_sys_role_scene_relation (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            role_id TEXT NOT NULL DEFAULT '',
            model_scene_id TEXT NOT NULL DEFAULT '',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            is_system TEXT NOT NULL DEFAULT '0'
        )""",
        """CREATE TABLE IF NOT EXISTS ontol_sys_user (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            password TEXT NOT NULL DEFAULT '',
            email TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '',
            org_id TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT '1',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            is_system TEXT NOT NULL DEFAULT '0',
            theme TEXT NOT NULL DEFAULT "01",
            lang TEXT NOT NULL DEFAULT 'zh_CN',
            current_project TEXT NOT NULL DEFAULT ''
        )""",
        """CREATE TABLE IF NOT EXISTS ontol_sys_user_dept (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            user_id TEXT NOT NULL DEFAULT '',
            org_id TEXT NOT NULL DEFAULT '',
            is_primary TEXT NOT NULL DEFAULT '0',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            is_system TEXT NOT NULL DEFAULT '0'
        )""",
        """CREATE TABLE IF NOT EXISTS ontol_sys_user_role (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            user_id TEXT NOT NULL DEFAULT '',
            role_id TEXT NOT NULL DEFAULT '',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '',
            update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            is_system TEXT NOT NULL DEFAULT '0'
        )"""
    ]
    for ddl in _SYS_DDL:
        sys_conn.execute(ddl)

    # ── 迁移：ontol_sys_user.lang 语言字段 ──
    su_cols = [r[1] for r in sys_conn.execute("PRAGMA table_info('ontol_sys_user')").fetchall()]
    if "lang" not in su_cols:
        sys_conn.execute("ALTER TABLE ontol_sys_user ADD COLUMN lang TEXT NOT NULL DEFAULT 'zh_CN'")
    # ── 迁移：ontol_sys_user.current_project 当前项目 ──
    if "current_project" not in su_cols:
        sys_conn.execute("ALTER TABLE ontol_sys_user ADD COLUMN current_project TEXT NOT NULL DEFAULT ''")

    # ── 迁移：ontol_sys_dept 补 dept_level + status ──
    sd_cols = [r[1] for r in sys_conn.execute("PRAGMA table_info('ontol_sys_dept')").fetchall()]
    if "dept_level" not in sd_cols:
        sys_conn.execute("ALTER TABLE ontol_sys_dept ADD COLUMN dept_level INTEGER NOT NULL DEFAULT 1")
    if "status" not in sd_cols:
        sys_conn.execute("ALTER TABLE ontol_sys_dept ADD COLUMN status TEXT NOT NULL DEFAULT '1'")

    # ── 迁移：ontol_sys_role 补 description + status（旧名 role_desc）──
    sr_cols = [r[1] for r in sys_conn.execute("PRAGMA table_info('ontol_sys_role')").fetchall()]
    if "description" not in sr_cols:
        sys_conn.execute("ALTER TABLE ontol_sys_role ADD COLUMN description TEXT")
    if "status" not in sr_cols:
        sys_conn.execute("ALTER TABLE ontol_sys_role ADD COLUMN status TEXT NOT NULL DEFAULT '1'")

    # ── 迁移：ontol_sys_permission 补 perm_type + description（旧名 perm_desc）──
    sp_cols = [r[1] for r in sys_conn.execute("PRAGMA table_info('ontol_sys_permission')").fetchall()]
    if "perm_type" not in sp_cols:
        sys_conn.execute("ALTER TABLE ontol_sys_permission ADD COLUMN perm_type TEXT NOT NULL DEFAULT ''")
    if "description" not in sp_cols:
        sys_conn.execute("ALTER TABLE ontol_sys_permission ADD COLUMN description TEXT")

    # ── 迁移：ontol_sys_role_group 补 role_ids + status + description（旧名 group_desc）──
    srg_cols = [r[1] for r in sys_conn.execute("PRAGMA table_info('ontol_sys_role_group')").fetchall()]
    if "role_ids" not in srg_cols:
        sys_conn.execute("ALTER TABLE ontol_sys_role_group ADD COLUMN role_ids TEXT NOT NULL DEFAULT ''")
    if "status" not in srg_cols:
        sys_conn.execute("ALTER TABLE ontol_sys_role_group ADD COLUMN status TEXT NOT NULL DEFAULT '1'")
    if "description" not in srg_cols:
        sys_conn.execute("ALTER TABLE ontol_sys_role_group ADD COLUMN description TEXT")

    # ── 迁移：ontol_sys_oper_log 补全字段 ──
    sol_cols = [r[1] for r in sys_conn.execute("PRAGMA table_info('ontol_sys_oper_log')").fetchall()]
    for col, col_def in [
        ("operator_name", "TEXT NOT NULL DEFAULT ''"),
        ("request_method", "TEXT NOT NULL DEFAULT ''"),
        ("request_params", "TEXT NOT NULL DEFAULT ''"),
        ("response_result", "TEXT NOT NULL DEFAULT ''"),
        ("status", "TEXT NOT NULL DEFAULT ''"),
        ("error_msg", "TEXT NOT NULL DEFAULT ''"),
        ("operate_time", "TEXT NOT NULL DEFAULT ''"),
    ]:
        if col not in sol_cols:
            sys_conn.execute(f"ALTER TABLE ontol_sys_oper_log ADD COLUMN {col} {col_def}")

    # ── 迁移：ontol_sys_login_log 补全字段 ──
    sll_cols = [r[1] for r in sys_conn.execute("PRAGMA table_info('ontol_sys_login_log')").fetchall()]
    for col, col_def in [
        ("login_location", "TEXT NOT NULL DEFAULT ''"),
        ("msg", "TEXT NOT NULL DEFAULT ''"),
        ("user_agent", "TEXT NOT NULL DEFAULT ''"),
    ]:
        if col not in sll_cols:
            sys_conn.execute(f"ALTER TABLE ontol_sys_login_log ADD COLUMN {col} {col_def}")

    # 新增页面菜单需兼容已初始化的系统库，不能只依赖手动种子入口。
    sys_conn.execute(
        "INSERT OR IGNORE INTO ontol_sys_menu("
        "id,name,path,parent_id,sort_order,icon,menu_type,create_time,is_system"
        ") VALUES(?,?,?,?,?,?,?,datetime('now'),'1')",
        ("44", "数字孪生", "/digital-twin", "0", 7, "monitor", "menu"),
    )
    sys_conn.execute(
        "INSERT OR IGNORE INTO ontol_sys_menu("
        "id,name,path,parent_id,sort_order,icon,menu_type,create_time,is_system"
        ") VALUES(?,?,?,?,?,?,?,datetime('now'),'1')",
        ("45", "本体治理", "/governance", "26", 3, "shield-check", "menu"),
    )
    sys_conn.execute(
        "INSERT OR IGNORE INTO ontol_sys_menu("
        "id,name,path,parent_id,sort_order,icon,menu_type,create_time,is_system"
        ") VALUES(?,?,?,?,?,?,?,datetime('now'),'1')",
        ("48", "运行日志中心", "/runtime-logs", "14", 9.5, "activity", "menu"),
    )
    sys_conn.execute(
        "INSERT OR IGNORE INTO ontol_sys_menu("
        "id,name,path,parent_id,sort_order,icon,menu_type,create_time,is_system"
        ") VALUES(?,?,?,?,?,?,?,datetime('now'),'1')",
        ("49", "MCP 管理", "/mcp-manage", "10", 1, "plug", "menu"),
    )
    for permission in [
        ("9", "governance:view", "查看本体治理", "menu", "本体治理", "查看发布、门禁、影响与证据"),
        ("10", "governance:edit", "编辑本体治理", "action", "本体治理", "创建发布草稿、规则及执行规则测试"),
        ("11", "governance:approve", "审批本体治理", "action", "本体治理", "审批、发布和废弃本体与规则版本"),
        ("12", "runtime-log:view", "查看运行日志", "menu", "运行日志中心", "查看智能体、会话与推理机运行记录"),
        ("PERM_SCENE_VIEW", "scene:view", "查看场景", "menu", "场景管理", "查看场景分类与场景列表"),
        ("PERM_SCENE_EDIT", "scene:edit", "编辑场景", "action", "场景管理", "维护场景分类和场景分类分配"),
        ("PERM_SCENE_DELETE", "scene:delete", "删除场景", "action", "场景管理", "删除非系统场景"),
        ("PERM_MCP_VIEW", "mcp:view", "查看 MCP 管理", "menu", "MCP 管理", "查看 MCP 服务和工具目录"),
        ("PERM_MCP_EDIT", "mcp:edit", "维护 MCP 管理", "action", "MCP 管理", "维护 MCP 服务、工具授权和连接测试"),
        ("PERM_MCP_EXECUTE", "mcp:execute", "执行 MCP 工具", "action", "MCP 管理", "允许 Agent 调用已授权 MCP 工具"),
        ("PERM_MCP_STDIO", "mcp:stdio", "维护 Stdio MCP", "action", "MCP 管理", "登记、测试或归档可执行主机命令的 Stdio MCP 服务"),
    ]:
        sys_conn.execute(
            "INSERT OR IGNORE INTO ontol_sys_permission(id,code,name,perm_type,module,description,create_time,is_system) "
            "VALUES(?,?,?,?,?,?,datetime('now'),'1')", permission,
        )
    sys_conn.execute(
        "INSERT OR IGNORE INTO ontol_sys_role_menu(id,name,code,role_id,menu_id,create_time,is_system) "
        "VALUES('RM_GOV_SUPER','','','1','45',datetime('now'),'1')"
    )
    sys_conn.execute(
        "INSERT OR IGNORE INTO ontol_sys_role_menu(id,name,code,role_id,menu_id,create_time,is_system) "
        "VALUES('RM_RUNTIME_LOG_SUPER','','','1','48',datetime('now'),'1')"
    )
    sys_conn.execute(
        "INSERT OR IGNORE INTO ontol_sys_role_menu(id,name,code,role_id,menu_id,create_time,is_system) "
        "VALUES('RM_MCP_SUPER','','','1','49',datetime('now'),'1')"
    )
    # 场景管理作为导航分组。
    sys_conn.execute(
        "UPDATE ontol_sys_menu SET path='javascript:void(0)' "
        "WHERE id='3' AND is_system='1'"
    )
    from business.tool.uuid_gen import new_id

    # 将已持久化的旧菜单路径收敛为唯一的新入口，并保留所有角色的菜单授权。
    sys_conn.execute(
        "UPDATE ontol_sys_menu SET path='/scene-chat-custom' "
        "WHERE id='47' AND is_system='1'"
    )
    scene_menu_candidates = sys_conn.execute(
        "SELECT id FROM ontol_sys_menu "
        "WHERE parent_id='3' AND path IN ('/scene-chat-test', '/scene-chat-custom') "
        "AND delete_flag='0' "
        "ORDER BY CASE WHEN id='47' AND is_system='1' THEN 0 ELSE 1 END, "
        "is_system DESC, sort_order, id"
    ).fetchall()
    if scene_menu_candidates:
        canonical_menu_id = scene_menu_candidates[0][0]
        sys_conn.execute(
            "UPDATE ontol_sys_menu SET path='/scene-chat-custom' WHERE id=?",
            (canonical_menu_id,),
        )
        for duplicate_menu in scene_menu_candidates[1:]:
            duplicate_menu_id = duplicate_menu[0]
            role_links = sys_conn.execute(
                "SELECT role_id, is_system FROM ontol_sys_role_menu "
                "WHERE menu_id=? AND delete_flag='0'",
                (duplicate_menu_id,),
            ).fetchall()
            for role_id, is_system in role_links:
                existing_link = sys_conn.execute(
                    "SELECT id FROM ontol_sys_role_menu "
                    "WHERE role_id=? AND menu_id=? AND delete_flag='0' LIMIT 1",
                    (role_id, canonical_menu_id),
                ).fetchone()
                if not existing_link:
                    sys_conn.execute(
                        "INSERT INTO ontol_sys_role_menu("
                        "id,name,code,role_id,menu_id,create_time,is_system"
                        ") VALUES(?,?,?,?,?,datetime('now'),?)",
                        (new_id(), "", "", role_id, canonical_menu_id, is_system),
                    )
            sys_conn.execute(
                "UPDATE ontol_sys_role_menu SET delete_flag='1' "
                "WHERE menu_id=? AND delete_flag='0'",
                (duplicate_menu_id,),
            )
            sys_conn.execute(
                "UPDATE ontol_sys_menu SET delete_flag='1' WHERE id=?",
                (duplicate_menu_id,),
            )

    scene_menu_specs = [
        ("场景配置", "/prompt-manager", 1, "settings"),
        ("定制化页面", "/scene-chat-custom", 2, "message-circle"),
    ]
    scene_menu_ids = []
    for menu_name, menu_path, menu_order, menu_icon in scene_menu_specs:
        existing_menu = sys_conn.execute(
            "SELECT id FROM ontol_sys_menu WHERE parent_id='3' AND path=? AND delete_flag='0' "
            "ORDER BY is_system DESC, sort_order, id LIMIT 1",
            (menu_path,),
        ).fetchone()
        if existing_menu:
            sys_conn.execute(
                "UPDATE ontol_sys_menu SET name=?, sort_order=?, icon=? "
                "WHERE id=? AND is_system='1'",
                (menu_name, menu_order, menu_icon, existing_menu[0]),
            )
            scene_menu_ids.append(existing_menu[0])
            continue
        scene_menu_id = new_id()
        sys_conn.execute(
            "INSERT INTO ontol_sys_menu("
            "id,name,path,parent_id,sort_order,icon,menu_type,create_time,is_system"
            ") VALUES(?,?,?,?,?,?,?,datetime('now'),'1')",
            (scene_menu_id, menu_name, menu_path, "3", menu_order, menu_icon, "menu"),
        )
        scene_menu_ids.append(scene_menu_id)
    for scene_menu_id in scene_menu_ids:
        sys_conn.execute(
            "INSERT OR IGNORE INTO ontol_sys_role_menu(id,name,code,role_id,menu_id,create_time,is_system) "
            "VALUES(?,'','','1',?,datetime('now'),'1')",
            ("RM_SCENE_" + scene_menu_id, scene_menu_id),
        )

    sys_conn.commit()
    sys_conn.close()


def _now() -> str:
    from business.tool.dateUtils import DateUtils
    return DateUtils.now()


_PG_PLACEHOLDER = re.compile(r'\$(\d+)')


def _adapt_pg_sql(sql: str, params: tuple) -> tuple[str, tuple]:
    matches = list(_PG_PLACEHOLDER.finditer(sql))
    if not matches:
        sql = sql.replace('ILIKE', 'LIKE')
        return sql, params
    new_params: list = []
    for m in matches:
        idx = int(m.group(1)) - 1
        if idx < len(params):
            new_params.append(params[idx])
        else:
            new_params.append(None)
    sql = _PG_PLACEHOLDER.sub('?', sql)
    sql = sql.replace('ILIKE', 'LIKE')
    return sql, tuple(new_params)


class _Conn:
    def __init__(self, path: str):
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")

    def _run(self, sql: str, params: tuple = ()) -> list[dict]:
        sql, params = _adapt_pg_sql(sql, params)
        cur = self._conn.execute(sql, params)
        rows = cur.fetchall()
        self._conn.commit()
        return [dict(r) for r in rows]

    def _run_one(self, sql: str, params: tuple = ()) -> Optional[dict]:
        rows = self._run(sql, params)
        return rows[0] if rows else None

    def _exec(self, sql: str, params: tuple = ()) -> str:
        sql, params = _adapt_pg_sql(sql, params)
        cur = self._conn.execute(sql, params)
        rowcount = cur.rowcount
        self._conn.commit()
        verb = (sql.strip().split() or [""])[0].upper()
        return f"{verb} {rowcount}"

    async def fetch(self, sql: str, *params: Any) -> list[dict]:
        return await asyncio.to_thread(self._run, sql, params)

    async def fetchrow(self, sql: str, *params: Any) -> Optional[dict]:
        return await asyncio.to_thread(self._run_one, sql, params)

    async def execute(self, sql: str, *params: Any) -> str:
        return await asyncio.to_thread(self._exec, sql, params)


class _AcquireContext:
    def __init__(self, conn: _Conn):
        self._conn = conn
    async def __aenter__(self) -> _Conn:
        return self._conn
    async def __aexit__(self, *args) -> None:
        pass


class _Pool:
    def __init__(self, path: str):
        self._conn = _Conn(path)
    def acquire(self) -> _AcquireContext:
        return _AcquireContext(self._conn)


_conn: Optional[_Conn] = None
_pool: Optional[_Pool] = None


def _rebuild_domain_model_parent_relation_contract(conn: sqlite3.Connection) -> None:
    """Upgrade the parent-relation column without changing any domain records."""
    legacy_table = "ontol_domain_model_parent_relation_legacy"
    base_columns = (
        "id", "name", "code", "domain_parent_id", "domain_parent_relation_type",
        "domain_level", "domain_description", "create_time", "create_user",
        "update_time", "update_user", "delete_flag", "is_system", "domain_synonym",
        "ontol_model_id", "query_variant", "db_dynamic_source", "version",
    )

    def quote_identifier(identifier: str) -> str:
        return '"' + identifier.replace('"', '""') + '"'

    legacy_columns = conn.execute("PRAGMA table_xinfo('ontol_domain_model')").fetchall()
    extra_column_definitions: list[str] = []
    extra_column_names: list[str] = []
    for column in legacy_columns:
        name, col_type, not_null, default, primary_key, hidden = column[1:7]
        if name in base_columns:
            continue
        if primary_key or hidden:
            raise RuntimeError(
                f"ontol_domain_model 包含无法安全升级的扩展列 {name}；请执行受控数据迁移"
            )
        definition = f"{quote_identifier(name)} {col_type or 'TEXT'}"
        if not_null:
            definition += " NOT NULL"
        if default is not None:
            definition += f" DEFAULT {default}"
        extra_column_definitions.append(definition)
        extra_column_names.append(name)

    custom_schema_objects = conn.execute("""
        SELECT type, name, sql FROM sqlite_master
        WHERE tbl_name='ontol_domain_model'
          AND type IN ('index', 'trigger')
          AND sql IS NOT NULL
          AND name NOT IN ('trg_odm_parent_relation_insert', 'trg_odm_parent_relation_update')
        ORDER BY CASE type WHEN 'index' THEN 0 ELSE 1 END, name
    """).fetchall()
    columns = base_columns + tuple(extra_column_names)
    column_sql = ", ".join(quote_identifier(name) for name in columns)
    foreign_keys_enabled = conn.execute("PRAGMA foreign_keys").fetchone()[0]
    legacy_alter_table = conn.execute("PRAGMA legacy_alter_table").fetchone()[0]
    # Keep child-table foreign keys pointed at ontol_domain_model while the parent
    # table is atomically replaced. SQLite otherwise rewrites them to the temporary name.
    conn.execute("PRAGMA foreign_keys=OFF")
    conn.execute("PRAGMA legacy_alter_table=ON")
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DROP TRIGGER IF EXISTS trg_odm_parent_relation_insert")
        conn.execute("DROP TRIGGER IF EXISTS trg_odm_parent_relation_update")
        conn.execute(f"ALTER TABLE ontol_domain_model RENAME TO {legacy_table}")
        conn.execute("""
            CREATE TABLE ontol_domain_model (
                id                             TEXT    PRIMARY KEY,
                name                           TEXT    NOT NULL DEFAULT '',
                code                           TEXT    NOT NULL DEFAULT '',
                domain_parent_id               TEXT,
                domain_parent_relation_type    TEXT    NOT NULL
                                                       CHECK (domain_parent_relation_type IN ('R_SUBCLASS_OF', 'R_CONTAINS')),
                domain_level                   INTEGER NOT NULL DEFAULT 0,
                domain_description             TEXT,
                create_time                    TEXT    NOT NULL DEFAULT '',
                create_user                    TEXT    NOT NULL DEFAULT '',
                update_time                    TEXT    NOT NULL DEFAULT '',
                update_user                    TEXT    NOT NULL DEFAULT '',
                delete_flag                    TEXT    NOT NULL DEFAULT '0',
                is_system                      TEXT    NOT NULL DEFAULT '0',
                domain_synonym                 TEXT,
                ontol_model_id                 TEXT    DEFAULT 'M_ENTITY',
                query_variant                  TEXT,
                db_dynamic_source              TEXT    NOT NULL DEFAULT '',
                version                        INTEGER NOT NULL DEFAULT 1
            )
        """)
        for definition in extra_column_definitions:
            conn.execute(f"ALTER TABLE ontol_domain_model ADD COLUMN {definition}")
        conn.execute(
            f"INSERT INTO ontol_domain_model ({column_sql}) "
            f"SELECT {column_sql} FROM {legacy_table}"
        )
        old_count = conn.execute(f"SELECT COUNT(*) FROM {legacy_table}").fetchone()[0]
        new_count = conn.execute("SELECT COUNT(*) FROM ontol_domain_model").fetchone()[0]
        if new_count != old_count:
            raise RuntimeError("ontol_domain_model 结构升级记录数校验失败")
        conn.execute(f"DROP TABLE {legacy_table}")
        for _, _, sql in custom_schema_objects:
            conn.execute(sql)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.execute(f"PRAGMA legacy_alter_table={legacy_alter_table}")
        conn.execute(f"PRAGMA foreign_keys={foreign_keys_enabled}")


async def create_sqlite_db(path: Optional[str] = None) -> _Pool:
    global _conn, _pool
    p = path or str(DB_PATH)
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    _conn = _Conn(p)
    _pool = _Pool(p)
    _ensure_sys_db()

    # ═══════════════════════════════════════════════════════════
    # 建表 (全部使用新列名: name / code)
    # ═══════════════════════════════════════════════════════════

    # ── 本体模型表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_model (
            id                             TEXT    PRIMARY KEY,
            ontol_parent_id                TEXT    NOT NULL DEFAULT '',
            name                           TEXT    NOT NULL DEFAULT '',
            ontol_model_status             TEXT    NOT NULL DEFAULT '0',
            ontol_model_desc               TEXT    NOT NULL DEFAULT '',
            create_id                      TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            update_id                      TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            code                           TEXT    NOT NULL DEFAULT '',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT '',
            ontol_type                     TEXT    NOT NULL DEFAULT '00',
            ontol_model_is_system          TEXT    NOT NULL DEFAULT '0',
            ontol_data_type                TEXT    NOT NULL DEFAULT '',
            ontol_model_type               TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 本体模型属性表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_model_attr (
            id                             TEXT    PRIMARY KEY,
            ontol_model_id                 TEXT    NOT NULL DEFAULT '',
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            attr_data_type                 TEXT    NOT NULL DEFAULT 'VARCHAR',
            attr_length                    TEXT    NOT NULL DEFAULT '',
            attr_digit                     TEXT    NOT NULL DEFAULT '',
            attr_is_only                   TEXT    NOT NULL DEFAULT '0',
            attr_cascade_colum             TEXT    NOT NULL DEFAULT '',
            attr_data_source_flag          TEXT    NOT NULL DEFAULT '',
            attr_data_source               TEXT    NOT NULL DEFAULT '',
            attr_required                  TEXT    NOT NULL DEFAULT '0',
            attr_default_value             TEXT    NOT NULL DEFAULT '',
            attr_example_value             TEXT    NOT NULL DEFAULT '',
            attr_is_system                 TEXT    NOT NULL DEFAULT '0',
            attr_order                     INTEGER NOT NULL DEFAULT 0,
            attr_desc                      TEXT    NOT NULL DEFAULT '',
            create_id                      TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT '',
            attr_mapping                   TEXT    NOT NULL DEFAULT '00',
            attr_format                    TEXT    NOT NULL DEFAULT '0',
            ds_node_cnt                    INT     NOT NULL DEFAULT 0,
            "check"                        TEXT    NOT NULL DEFAULT '',
            check_val                      TEXT    NOT NULL DEFAULT '',
            check_msg                      TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 领域字段表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_domain_attr (
            id                             TEXT    PRIMARY KEY,
            domain_model_id                TEXT    NOT NULL DEFAULT '',
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            attr_data_type                 TEXT    NOT NULL DEFAULT 'VARCHAR',
            attr_length                    TEXT    NOT NULL DEFAULT '',
            attr_digit                     TEXT    NOT NULL DEFAULT '',
            attr_is_only                   TEXT    NOT NULL DEFAULT '0',
            attr_cascade_colum             TEXT    NOT NULL DEFAULT '',
            attr_data_source_flag          TEXT    NOT NULL DEFAULT '',
            attr_data_source               TEXT    NOT NULL DEFAULT '',
            attr_required                  TEXT    NOT NULL DEFAULT '0',
            attr_default_value             TEXT    NOT NULL DEFAULT '',
            attr_is_system                 TEXT    NOT NULL DEFAULT '0',
            attr_order                     INTEGER NOT NULL DEFAULT 0,
            attr_desc                      TEXT    NOT NULL DEFAULT '',
            attr_format                    TEXT    NOT NULL DEFAULT '0',
            create_id                      TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            "check"                        TEXT    NOT NULL DEFAULT '',
            check_val                      TEXT    NOT NULL DEFAULT '',
            check_msg                      TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 行为主体模板表 (ontol_feature_model) ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_feature_model (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            feature_parent_id                TEXT    NOT NULL DEFAULT '',
            feature_level                    INTEGER NOT NULL DEFAULT 0,
            feature_description              TEXT    NOT NULL DEFAULT '',
            feature_synonym                  TEXT    NOT NULL DEFAULT '',
            ontol_model_id                 TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            ontol_domain_model_id          TEXT    NOT NULL DEFAULT '',
            db_dynamic_source              TEXT    NOT NULL DEFAULT '',
            relation_type                  TEXT    NOT NULL DEFAULT '',
            version                        INTEGER NOT NULL DEFAULT 1
        )""")

    # ── 行为主体节点表 (ontol_feature_attr) ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_feature_attr (
            id                             TEXT    PRIMARY KEY,
            feature_model_id                 TEXT    NOT NULL DEFAULT '',
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            attr_data_type                 TEXT    NOT NULL DEFAULT '00',
            attr_length                    TEXT    NOT NULL DEFAULT '',
            attr_digit                     TEXT    NOT NULL DEFAULT '',
            attr_is_only                   TEXT    NOT NULL DEFAULT '0',
            attr_cascade_colum             TEXT    NOT NULL DEFAULT '',
            attr_data_source_flag          TEXT    NOT NULL DEFAULT '',
            attr_data_source               TEXT    NOT NULL DEFAULT '',
            attr_required                  TEXT    NOT NULL DEFAULT '0',
            attr_default_value             TEXT    NOT NULL DEFAULT '',
            attr_is_system                 TEXT    NOT NULL DEFAULT '0',
            attr_order                     INTEGER NOT NULL DEFAULT 0,
            attr_desc                      TEXT    NOT NULL DEFAULT '',
            attr_format                    TEXT    NOT NULL DEFAULT '0',
            "check"                        TEXT    NOT NULL DEFAULT '',
            check_val                      TEXT    NOT NULL DEFAULT '',
            check_msg                      TEXT    NOT NULL DEFAULT '',
            create_id                      TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            "order"                        INTEGER NOT NULL DEFAULT 0,
            ontol_model_id                 TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 场景表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_model_scene (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            scene_desc                     TEXT    NOT NULL DEFAULT '',
            create_id                      TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            scene_is_system                TEXT    NOT NULL DEFAULT "0",
            parent_scene_id                TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 场景分类与场景分配表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_scene_category (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            parent_id                      TEXT    NOT NULL DEFAULT '',
            category_desc                  TEXT    NOT NULL DEFAULT '',
            sort_order                     INTEGER NOT NULL DEFAULT 0,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            update_time                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_scene_category_assignment (
            id                             TEXT    PRIMARY KEY,
            scene_id                       TEXT    NOT NULL,
            category_id                    TEXT    NOT NULL,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            update_time                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            UNIQUE(scene_id, category_id)
        )""")
    _conn._exec("CREATE INDEX IF NOT EXISTS idx_scene_category_parent ON ontol_scene_category(parent_id, sort_order)")
    _conn._exec("CREATE INDEX IF NOT EXISTS idx_scene_category_assignment_scene ON ontol_scene_category_assignment(scene_id, delete_flag)")
    _conn._exec("CREATE INDEX IF NOT EXISTS idx_scene_category_assignment_category ON ontol_scene_category_assignment(category_id, delete_flag)")

    # ── 场景提示词表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_scene_prompt (
            id                             TEXT    PRIMARY KEY,
            scene_id                       TEXT    NOT NULL DEFAULT '',
            name                           TEXT    NOT NULL DEFAULT '',
            prompt_content                 TEXT    NOT NULL DEFAULT '',
            prompt_desc                    TEXT    NOT NULL DEFAULT '',
            create_id                      TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            prompt_description             TEXT    NOT NULL DEFAULT '',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 场景推演配置：固定图节点与推理规则 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_scene_node (
            id                             TEXT    PRIMARY KEY,
            scene_id                       TEXT    NOT NULL,
            node_id                        TEXT    NOT NULL,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            UNIQUE(scene_id, node_id)
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_scene_reasoning_rule (
            id                             TEXT    PRIMARY KEY,
            scene_id                       TEXT    NOT NULL,
            rule_name                      TEXT    NOT NULL,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            UNIQUE(scene_id, rule_name)
        )""")

    # ── 词典表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_scene_dictionary (
            id                             TEXT    PRIMARY KEY,
            scene_id                       TEXT    NOT NULL DEFAULT '',
            name                           TEXT    NOT NULL DEFAULT '',
            dictionary_type_id             TEXT    NOT NULL DEFAULT '00',
            dictionary_content             TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            translation                    TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 词典类型表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_dictionary_type (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            dictionary_description         TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            parent_id                      TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 数据源类型表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_datasource_type (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            datasource_description         TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 数据源配置表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_datasource (
            id                             INTEGER PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            username                       TEXT    NOT NULL DEFAULT '',
            password                       TEXT    NOT NULL DEFAULT '',
            config_extra                   TEXT    NOT NULL DEFAULT '{}',
            status                         INTEGER NOT NULL DEFAULT 1,
            created_by                     TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            ontol_datasource_type_id       TEXT    NOT NULL DEFAULT '',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT '',
            url_path                       TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 数据源日志表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_datasource_log (
            id                             TEXT    PRIMARY KEY,
            ontol_datasource_id            TEXT    NOT NULL DEFAULT '',
            biz_id                         TEXT    NOT NULL DEFAULT '',
            batch_no                       TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 场景词条关联表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_scene_dictionary_relation (
            id                             TEXT    PRIMARY KEY,
            scene_id                       TEXT    NOT NULL DEFAULT '',
            ontol_scene_dictionary_id      TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT '',
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            ontol_dictionary_type_id       TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 语义翻译/分类表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_semantic_mapping_type (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            ontol_semantic_mapping_content TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_semantic_mapping (
            id                             TEXT    PRIMARY KEY,
            scene_id                       TEXT    NOT NULL DEFAULT '',
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            dictionary_type_id             TEXT    NOT NULL DEFAULT '',
            translation                    TEXT    NOT NULL DEFAULT '',
            dictionary_content             TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_scene_semantic_relation (
            id                             TEXT    PRIMARY KEY,
            scene_id                       TEXT    NOT NULL DEFAULT '',
            semantic_mapping_type_id       TEXT    NOT NULL DEFAULT '',
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")

# ── LLM 模型配置表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_llm_config (
            id                             TEXT    PRIMARY KEY,
            llm_type_config_id             TEXT    NOT NULL DEFAULT '',
            name                           TEXT    NOT NULL DEFAULT '',
            llm_url                        TEXT    NOT NULL DEFAULT '',
            llm_key                        TEXT    NOT NULL DEFAULT '',
            llm_description                TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            llm_model                      TEXT    NOT NULL DEFAULT '',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT '',
            is_default                     TEXT    NOT NULL DEFAULT '0',
            temperature                    REAL    NOT NULL DEFAULT 0,
            max_tokens                     INTEGER NOT NULL DEFAULT 8192,
            timeout                        INTEGER NOT NULL DEFAULT 120
        )""")

    # ── LLM 类型配置表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_llm_type_config (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            llm_description                TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 审核日志表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_audit_log (
            id                             TEXT    PRIMARY KEY,
            node_id                        TEXT    NOT NULL DEFAULT '',
            batch_id                       TEXT    NOT NULL DEFAULT '',
            trigger_source                 TEXT    NOT NULL DEFAULT 'MANUAL',
            prompt_template                TEXT    NOT NULL DEFAULT '',
            audit_status                   TEXT    NOT NULL DEFAULT 'REVIEW',
            llm_score                      REAL    NOT NULL DEFAULT '',
            fail_reason                    TEXT    NOT NULL DEFAULT '',
            suggested_data                 TEXT    NOT NULL DEFAULT '',
            input_snapshot                 TEXT    NOT NULL DEFAULT '',
            llm_raw_output                 TEXT    NOT NULL DEFAULT '',
            token_usage                    TEXT    NOT NULL DEFAULT '',
            model_version                  TEXT    NOT NULL DEFAULT '',
            duration_ms                    INTEGER NOT NULL DEFAULT '',
            reviewer_id                    TEXT    NOT NULL DEFAULT '',
            review_comment                 TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")

    # ── 领域表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_domain_model (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            domain_parent_id               TEXT,
            domain_parent_relation_type    TEXT    NOT NULL
                                                   CHECK (domain_parent_relation_type IN ('R_SUBCLASS_OF', 'R_CONTAINS')),
            domain_level                   INTEGER NOT NULL DEFAULT 0,
            domain_description             TEXT,
            create_time                    TEXT    NOT NULL DEFAULT '',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            domain_synonym                 TEXT,
            ontol_model_id                 TEXT    DEFAULT 'M_ENTITY',
            query_variant                  TEXT,
            db_dynamic_source              TEXT    NOT NULL DEFAULT '',
            version                        INTEGER NOT NULL DEFAULT 1
        )""")

    # ── 动态函数类型表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_dynamic_api_type (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            function_description           TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT ''
        )""")
    _conn._exec("CREATE INDEX IF NOT EXISTS idx_oft_del ON ontol_dynamic_api_type(delete_flag)")

    # ── 动态函数配置表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_dynamic_api (
            id                             TEXT    PRIMARY KEY,
            dynamic_api_type_id               TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            name                           TEXT    NOT NULL DEFAULT '',
            dynamic_api_classpath             TEXT    NOT NULL DEFAULT '',
            request_type                   TEXT    NOT NULL DEFAULT '00',
            content_type                   TEXT    NOT NULL DEFAULT '00',
            dynamic_api_timeout_ms            INTEGER NOT NULL DEFAULT 30000,
            dynamic_api_max_retry             INTEGER NOT NULL DEFAULT 0,
            status                         INTEGER NOT NULL DEFAULT 1,
            description                    TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")

    # [FEAT] 副本推演配置表 — 纯配置（名称/状态/置信度），不含初始节点信息
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_cope_config (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            cope_version_status            TEXT    NOT NULL DEFAULT '00',
            description                    TEXT    NOT NULL DEFAULT '',
            confidence                     REAL    NOT NULL DEFAULT 0.8,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            cope_mode                      TEXT    NOT NULL DEFAULT '02',
            max_depth                      INT     NOT NULL DEFAULT 10,
            precondition                   TEXT    NOT NULL DEFAULT '',
            weight_mode                    TEXT    NOT NULL DEFAULT 'highest'
        )""")

    # [FEAT] 副本-初始节点关系表 — 一个副本可绑定多个初始节点（逗号分隔）
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_cope_version_relation (
            id                             TEXT    PRIMARY KEY,
            ontol_cope_config_id           TEXT    NOT NULL DEFAULT '',
            init_note_id                   TEXT    NOT NULL DEFAULT '',
            init_note_name                 TEXT    NOT NULL DEFAULT '',
            target_note_id                 TEXT    NOT NULL DEFAULT '',
            target_note_name               TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT '',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            init_rel_id                    TEXT    NOT NULL DEFAULT '',
            init_rel_name                  TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 对话表 (ontol_char) ── [FEAT] 对话主表，主键 id 即 chat_id
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_char (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")

    # ── 智能运行日志：一条对话请求为一条运行，步骤事件按分类归档 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_runtime_run (
            id                             TEXT    PRIMARY KEY,
            scene_id                       TEXT    NOT NULL DEFAULT '',
            chat_id                        TEXT    NOT NULL DEFAULT '',
            page_path                      TEXT    NOT NULL DEFAULT '',
            model_id                       TEXT    NOT NULL DEFAULT '',
            status                         TEXT    NOT NULL DEFAULT 'RUNNING',
            user_message                   TEXT    NOT NULL DEFAULT '',
            assistant_message              TEXT    NOT NULL DEFAULT '',
            error_message                  TEXT    NOT NULL DEFAULT '',
            started_at                     TEXT    NOT NULL DEFAULT '',
            ended_at                       TEXT    NOT NULL DEFAULT '',
            duration_ms                    INTEGER NOT NULL DEFAULT 0,
            login_user                     TEXT,
            org_department                 TEXT,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_runtime_log (
            id                             TEXT    PRIMARY KEY,
            run_id                         TEXT    NOT NULL DEFAULT '',
            scene_id                       TEXT    NOT NULL DEFAULT '',
            chat_id                        TEXT    NOT NULL DEFAULT '',
            category                       TEXT    NOT NULL DEFAULT '',
            event_type                     TEXT    NOT NULL DEFAULT '',
            status                         TEXT    NOT NULL DEFAULT '',
            message                        TEXT    NOT NULL DEFAULT '',
            payload_json                   TEXT    NOT NULL DEFAULT '{}',
            sequence_no                    INTEGER NOT NULL DEFAULT 0,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")
    _runtime_run_cols = {r["name"] for r in _conn._run("PRAGMA table_info('ontol_runtime_run')")}
    for column in ("login_user", "org_department"):
        if column not in _runtime_run_cols:
            _conn._exec(f"ALTER TABLE ontol_runtime_run ADD COLUMN {column} TEXT")

    # ── 对话-推演副本关联表 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_chat_cope_version_relation (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            chat_id                        TEXT    NOT NULL DEFAULT '',
            cope_version_id                TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")

    # ═══ 态势模式专用表（独立于沙盘推演） ═══
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_situation_cope_config (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            cope_version_status            TEXT    NOT NULL DEFAULT '00',
            description                    TEXT    NOT NULL DEFAULT '',
            confidence                     REAL    NOT NULL DEFAULT 0.8,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            cope_mode                      TEXT    NOT NULL DEFAULT '02',
            max_depth                      INT     NOT NULL DEFAULT 10,
            precondition                   TEXT    NOT NULL DEFAULT '',
            weight_mode                    TEXT    NOT NULL DEFAULT 'highest'
        )""")

    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_situation_cope_version_relation (
            id                             TEXT    PRIMARY KEY,
            ontol_situation_cope_config_id  TEXT    NOT NULL DEFAULT '',
            init_note_id                   TEXT    NOT NULL DEFAULT '',
            init_note_name                 TEXT    NOT NULL DEFAULT '',
            target_note_id                 TEXT    NOT NULL DEFAULT '',
            target_note_name               TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT '',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            init_rel_id                    TEXT    NOT NULL DEFAULT '',
            init_rel_name                  TEXT    NOT NULL DEFAULT ''
        )""")

    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_chat_situation_cope_version_relation (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            chat_id                        TEXT    NOT NULL DEFAULT '',
            cope_version_id                TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")

    # ── 数据管道表 ── [FEAT] 二维表任务管理，含9通用字段 + 拖拽排序权重
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_task (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            description                    TEXT    NOT NULL DEFAULT '',
            status                         TEXT    NOT NULL DEFAULT 'TODO',
            priority                       INTEGER NOT NULL DEFAULT 3,
            sort_order                     REAL    NOT NULL DEFAULT 0.0,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            is_scheduled                   TEXT    NOT NULL DEFAULT '0',
            cron_expression                TEXT    NOT NULL DEFAULT '',
            schedule_params                TEXT    NOT NULL DEFAULT '',
            schedule_timezone              TEXT    NOT NULL DEFAULT 'Asia/Shanghai'
        )""")

    # ── 定时任务调度表 ── [FEAT] Celery Beat 调度器表，不走业务CRUD，不套用9通用字段
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_scheduled_jobs (
            id                             INTEGER PRIMARY KEY,
            task_name                      TEXT    NOT NULL DEFAULT '',
            task_description               TEXT    NOT NULL DEFAULT '',
            cron_expression                TEXT    NOT NULL DEFAULT '',
            timezone                       TEXT    NOT NULL DEFAULT 'Asia/Shanghai',
            business_params                TEXT    NOT NULL DEFAULT '{}',
            is_active                      INTEGER NOT NULL DEFAULT 1,
            created_at                     TEXT    NOT NULL DEFAULT (datetime('now')),
            updated_at                     TEXT    NOT NULL DEFAULT (datetime('now')),
            ontol_task_id                  TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 任务编排-流程表 ── [FEAT] ReactFlow 画布流程定义
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_task_flow (
            id                             INTEGER PRIMARY KEY,
            ontol_task_id                  TEXT    NOT NULL DEFAULT '',
            flow_name                      TEXT    NOT NULL DEFAULT '',
            flow_key                       TEXT    NOT NULL DEFAULT '',
            description                    TEXT    NOT NULL DEFAULT '',
            viewport                       TEXT    NOT NULL DEFAULT "{}",
            status                         INTEGER NOT NULL DEFAULT 0,
            created_by                     TEXT    NOT NULL DEFAULT '',
            created_at                     TEXT    NOT NULL DEFAULT (datetime('now')),
            updated_at                     TEXT    NOT NULL DEFAULT (datetime('now')),
            flow_type                      TEXT    NOT NULL DEFAULT 'agent'
        )""")

    # ── 任务编排-节点表 ── [FEAT] ReactFlow 画布节点
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_task_nodes (
            id                             INTEGER PRIMARY KEY,
            flow_id                        INTEGER NOT NULL DEFAULT '',
            node_id                        TEXT    NOT NULL DEFAULT '',
            node_type                      TEXT    NOT NULL DEFAULT 'default',
            position_x                     REAL    NOT NULL DEFAULT 0,
            position_y                     REAL    NOT NULL DEFAULT 0,
            label                          TEXT    NOT NULL DEFAULT '',
            node_data                      TEXT    NOT NULL DEFAULT "{}",
            style_config                   TEXT    NOT NULL DEFAULT "{}",
            is_active                      INTEGER NOT NULL DEFAULT 1,
            created_at                     TEXT    NOT NULL DEFAULT (datetime('now')),
            updated_at                     TEXT    NOT NULL DEFAULT (datetime('now')),
            flow_type                      TEXT    NOT NULL DEFAULT 'agent'
        )""")

    # ── 任务编排-边表 ── [FEAT] ReactFlow 画布连线
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_task_edges (
            id                             INTEGER PRIMARY KEY,
            flow_id                        INTEGER NOT NULL DEFAULT '',
            edge_id                        TEXT    NOT NULL DEFAULT '',
            source_node_id                 TEXT    NOT NULL DEFAULT '',
            target_node_id                 TEXT    NOT NULL DEFAULT '',
            source_handle                  TEXT    NOT NULL DEFAULT '',
            target_handle                  TEXT    NOT NULL DEFAULT '',
            edge_type                      TEXT    NOT NULL DEFAULT 'default',
            edge_data                      TEXT    NOT NULL DEFAULT "{}",
            style_config                   TEXT    NOT NULL DEFAULT "{}",
            created_at                     TEXT    NOT NULL DEFAULT (datetime('now')),
            updated_at                     TEXT    NOT NULL DEFAULT (datetime('now'))
        )""")

    # ── 任务编排-执行实例表 ── [FEAT] 每次流程运行时创建一条实例
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_task_execution (
            id                             TEXT    PRIMARY KEY,
            task_id                        TEXT    NOT NULL DEFAULT '',
            flow_id                        INTEGER NOT NULL DEFAULT '',
            trigger_user_id                TEXT    NOT NULL DEFAULT '',
            start_time                     TEXT    NOT NULL DEFAULT (datetime('now')),
            end_time                       TEXT    NOT NULL DEFAULT '',
            status                         INTEGER NOT NULL DEFAULT 0,
            error_message                  TEXT    NOT NULL DEFAULT '',
            created_at                     TEXT    NOT NULL DEFAULT (datetime('now')),
            updated_at                     TEXT    NOT NULL DEFAULT (datetime('now'))
        )""")

    # ── 任务编排-节点执行记录表 ── [FEAT] 每个节点在某次执行中的运行记录（含 input/output JSON）
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_task_node_execution (
            id                             TEXT    PRIMARY KEY,
            execution_id                   TEXT    NOT NULL DEFAULT '',
            node_id                        INTEGER NOT NULL DEFAULT '',
            status                         INTEGER NOT NULL DEFAULT 0,
            input_data                     TEXT    NOT NULL DEFAULT '{}',
            output_data                    TEXT    NOT NULL DEFAULT '{}',
            start_time                     TEXT    NOT NULL DEFAULT '',
            end_time                       TEXT    NOT NULL DEFAULT '',
            created_at                     TEXT    NOT NULL DEFAULT (datetime('now')),
            updated_at                     TEXT    NOT NULL DEFAULT (datetime('now'))
        )""")

    # ── 任务编排-节点类型定义表 ── [FEAT] 画布左侧面板节点类型元数据，统一入口
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_task_node_type (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            flow_type                      TEXT    NOT NULL DEFAULT '',
            group_label                    TEXT    NOT NULL DEFAULT '',
            node_type_label                TEXT    NOT NULL DEFAULT '',
            node_type_desc                 TEXT    NOT NULL DEFAULT '',
            color                          TEXT    NOT NULL DEFAULT '#64748b',
            border_radius                  TEXT    NOT NULL DEFAULT '6px',
            input_schema                   TEXT    NOT NULL DEFAULT '{}',
            output_schema                  TEXT    NOT NULL DEFAULT '{}',
            sort_order                     INTEGER NOT NULL DEFAULT 0,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '1'
        )""")

    # ── 任务编排-节点运行时配置表 ── [FEAT] 每个画布节点的具体配置（数据源ID/查询SQL/字段映射等），与 node_data 分离
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_task_node_config (
            id                             TEXT    PRIMARY KEY,
            flow_node_id                   INTEGER NOT NULL DEFAULT '',
            config_type                    TEXT    NOT NULL DEFAULT '',
            config_data                    TEXT    NOT NULL DEFAULT '{}',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")

    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_upload_log (
            id                             TEXT    PRIMARY KEY,
            filename                       TEXT    NOT NULL DEFAULT '',
            file_size                      INTEGER NOT NULL DEFAULT 0,
            file_type                      TEXT    NOT NULL DEFAULT '',
            parse_model_id                 TEXT    NOT NULL DEFAULT '',
            current_step                   TEXT    NOT NULL DEFAULT 'uploaded',
            step_upload_status             TEXT    NOT NULL DEFAULT 'pending',
            step_upload_msg                TEXT    NOT NULL DEFAULT '',
            step_parse_status              TEXT    NOT NULL DEFAULT 'pending',
            step_parse_duration_ms         INTEGER NOT NULL DEFAULT 0,
            step_parse_msg                 TEXT    NOT NULL DEFAULT '',
            step_fill_status               TEXT    NOT NULL DEFAULT 'pending',
            step_fill_duration_ms          INTEGER NOT NULL DEFAULT 0,
            step_fill_msg                  TEXT    NOT NULL DEFAULT '',
            step_import_status             TEXT    NOT NULL DEFAULT 'pending',
            step_import_duration_ms        INTEGER NOT NULL DEFAULT 0,
            step_import_msg                TEXT    NOT NULL DEFAULT '',
            import_progress                TEXT    NOT NULL DEFAULT '{}',
            entity_count                   INTEGER NOT NULL DEFAULT 0,
            relationship_count             INTEGER NOT NULL DEFAULT 0,
            nodes_created                  INTEGER NOT NULL DEFAULT 0,
            edges_created                  INTEGER NOT NULL DEFAULT 0,
            filled_count                   INTEGER NOT NULL DEFAULT 0,
            chunks_total                   INTEGER NOT NULL DEFAULT 0,
            chunks_success                 INTEGER NOT NULL DEFAULT 0,
            chunks_failed                  INTEGER NOT NULL DEFAULT 0,
            parse_snapshot                 TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")

    # ── 项目管理表 ── [FEAT] 项目管理，记录项目描述等基础信息
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_project_management (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            project_desc                   TEXT    NOT NULL DEFAULT '',
            status                         TEXT    NOT NULL DEFAULT '0',
            create_time                    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            biz_data_path                  TEXT    NOT NULL DEFAULT '',
            graph_data_path                TEXT    NOT NULL DEFAULT '',
            chromadb_path                  TEXT    NOT NULL DEFAULT ''
        )""")

    # ── 项目-角色绑定表 ── [FEAT] 一个项目可绑定多个角色
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_project_role_relation (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            project_id                     TEXT    NOT NULL DEFAULT '',
            role_id                        TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")

    # ── 编码设置表 ── [FEAT] 编码规则配置，支持常量+数字/时间/序号
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_code_config (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code                           TEXT    NOT NULL DEFAULT '',
            prefix                         TEXT    NOT NULL DEFAULT '',
            code_type                      TEXT    NOT NULL DEFAULT '00',
            date_format                    TEXT    NOT NULL DEFAULT '%Y%m%d',
            seq_start                      INTEGER NOT NULL DEFAULT 1,
            seq_step                       INTEGER NOT NULL DEFAULT 1,
            num_digits                     INTEGER NOT NULL DEFAULT 4,
            description                    TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0',
            suffix                         TEXT    NOT NULL DEFAULT '',
            current_value                  INTEGER NOT NULL DEFAULT 0
        )""")

    # ── 编码-领域模板绑定表 ── [FEAT] 编码规则关联业务领域模板
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_code_config_relation (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            code_config_id                 TEXT    NOT NULL DEFAULT '',
            model_id                       TEXT    NOT NULL DEFAULT '',
            code_config_relation_type      TEXT    NOT NULL DEFAULT '00',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")

    # ── 长期记忆表 ── [FEAT] AI 长期记忆 — 用户特征/偏好/上下文事实
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_long_term_facts (
            id                             TEXT    PRIMARY KEY,
            user_id                        TEXT    NOT NULL DEFAULT '',
            fact_key                       TEXT    NOT NULL DEFAULT '',
            fact_value                     TEXT    NOT NULL DEFAULT '',
            confidence                     REAL    NOT NULL DEFAULT 0.95,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")

    # ── 情景记忆表 ── [FEAT] AI 情景记忆 — 对话事件摘要/会话记忆
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_episodic_memories (
            id                             TEXT    PRIMARY KEY,
            user_id                        TEXT    NOT NULL DEFAULT '',
            session_id                     TEXT    NOT NULL DEFAULT '',
            summary                        TEXT    NOT NULL DEFAULT '',
            event_metadata                 TEXT    NOT NULL DEFAULT '{}',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")

    # ═══════════════════════════════════════════════════════════
    # 迁移：补全通用字段 (ADD COLUMN / DROP COLUMN / RENAME)
    # ═══════════════════════════════════════════════════════════

    # ── 迁移：ontol_function_type → ontol_dynamic_api_type、ontol_function → ontol_dynamic_api (2026-08-29) ──
    _all_tables = [r["name"] for r in _conn._run("SELECT name FROM sqlite_master WHERE type='table'")]
    if "ontol_function_type" in _all_tables:
        # CREATE TABLE IF NOT EXISTS 已按新名建空表，先删空表再改名老表（保留数据）
        _conn._exec("DROP TABLE IF EXISTS ontol_dynamic_api_type")
        _conn._exec("ALTER TABLE ontol_function_type RENAME TO ontol_dynamic_api_type")
    if "ontol_function" in _all_tables:
        _conn._exec("DROP TABLE IF EXISTS ontol_dynamic_api")
        _conn._exec("ALTER TABLE ontol_function RENAME TO ontol_dynamic_api")

    # ── 迁移：ontol_project_management 删除 sys_user_path ──
    _pm_rows = _conn._run("PRAGMA table_info('ontol_project_management')")
    _pm_cols = [r["name"] for r in _pm_rows]
    if "sys_user_path" in _pm_cols:
        _conn._exec("ALTER TABLE ontol_project_management DROP COLUMN sys_user_path")
    if "chromadb_path" not in _pm_cols:
        _conn._exec("ALTER TABLE ontol_project_management ADD COLUMN chromadb_path TEXT NOT NULL DEFAULT ''")

    _MIGRATE_TABLES = [
        "ontol_model","ontol_model_attr","ontol_model_scene","ontol_scene_prompt",
        "ontol_scene_dictionary","ontol_dictionary_type","ontol_datasource_type",
        "ontol_datasource","ontol_datasource_log","ontol_scene_dictionary_relation",
        "ontol_llm_config","ontol_llm_type_config","ontol_dynamic_api_type","ontol_dynamic_api",
        "ontol_cope_config","ontol_cope_version_relation","ontol_chat_cope_version_relation",
        "ontol_audit_log","ontol_domain_model","ontol_char",
        "ontol_task","ontol_project_management","ontol_project_role_relation","ontol_upload_log","ontol_domain_attr",
        "ontol_feature_model","ontol_feature_attr",
        "ontol_semantic_mapping","ontol_semantic_mapping_type","ontol_scene_semantic_relation",
        "ontol_code_config","ontol_code_config_relation","ontol_long_term_facts","ontol_episodic_memories",
    ]
    for tbl in _MIGRATE_TABLES:
        cols = [r["name"] for r in _conn._run(f"PRAGMA table_info('{tbl}')")]
        if "create_user" not in cols:
            _conn._exec(f"ALTER TABLE {tbl} ADD COLUMN create_user TEXT NOT NULL DEFAULT ''")
        if "update_time" not in cols:
            _conn._exec(f"ALTER TABLE {tbl} ADD COLUMN update_time TEXT NOT NULL DEFAULT ''")
        if "update_user" not in cols:
            _conn._exec(f"ALTER TABLE {tbl} ADD COLUMN update_user TEXT NOT NULL DEFAULT ''")
        if "delete_flag" not in cols:
            _conn._exec(f"ALTER TABLE {tbl} ADD COLUMN delete_flag TEXT NOT NULL DEFAULT '0'")
        if "is_system" not in cols:
            _conn._exec(f"ALTER TABLE {tbl} ADD COLUMN is_system TEXT NOT NULL DEFAULT '0'")

    # ── 场景启用状态迁移：1=启动，0=关闭 ──
    _scene_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_model_scene')")]
    if "enabled" not in _scene_cols:
        _conn._exec("ALTER TABLE ontol_model_scene ADD COLUMN enabled TEXT NOT NULL DEFAULT '1'")

    # ── 专项：ontol_dynamic_api 去掉 function_type、function_method，新增 request_type (00=GET 01=POST) ──
    _fn_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_dynamic_api')")]
    if "function_type" in _fn_cols:
        # 先删依赖 function_type 的旧索引，否则 DROP COLUMN 会因索引依赖报错
        _conn._exec("DROP INDEX IF EXISTS idx_ofunc_type")
        _conn._exec("ALTER TABLE ontol_dynamic_api DROP COLUMN function_type")
    if "function_method" in _fn_cols:
        _conn._exec("ALTER TABLE ontol_dynamic_api DROP COLUMN function_method")
    if "request_type" not in _fn_cols:
        _conn._exec("ALTER TABLE ontol_dynamic_api ADD COLUMN request_type TEXT NOT NULL DEFAULT '00'")
    if "content_type" not in _fn_cols:
        _conn._exec("ALTER TABLE ontol_dynamic_api ADD COLUMN content_type TEXT NOT NULL DEFAULT '00'")

    # ── 迁移：ontol_dynamic_api 列名 function_type_id → dynamic_api_type_id ──
    _fn_cols2 = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_dynamic_api')")]
    if "function_type_id" in _fn_cols2 and "dynamic_api_type_id" not in _fn_cols2:
        _conn._exec("ALTER TABLE ontol_dynamic_api RENAME COLUMN function_type_id TO dynamic_api_type_id")

    # ── 迁移：ontol_dynamic_api 列名 function_* → dynamic_api_* (classpath/timeout_ms/max_retry) ──
    _api_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_dynamic_api')")]
    for _old_col, _new_col in [
        ("function_classpath", "dynamic_api_classpath"),
        ("function_timeout_ms", "dynamic_api_timeout_ms"),
        ("function_max_retry", "dynamic_api_max_retry"),
    ]:
        if _old_col in _api_cols and _new_col not in _api_cols:
            _conn._exec(f"ALTER TABLE ontol_dynamic_api RENAME COLUMN {_old_col} TO {_new_col}")
            _api_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_dynamic_api')")]

    # ── 专项：ontol_datasource 补 code（9 通用字段） ──
    ods_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_datasource')")]
    if "code" not in ods_cols:
        _conn._exec("ALTER TABLE ontol_datasource ADD COLUMN code TEXT NOT NULL DEFAULT ''")

    # ── 专项：ontol_datasource_type 补 code（id 原存编码 → 迁移为 uuid 主键 + code 存编码） ──
    odst_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_datasource_type')")]
    if "code" not in odst_cols:
        _conn._exec("ALTER TABLE ontol_datasource_type ADD COLUMN code TEXT NOT NULL DEFAULT ''")
    # id 编码 → 固定 uuid 迁移（旧数据 id 存了 DB_MYSQL 等编码）
    _dst_code_map = {
        "DB_MYSQL": "a1b2c3d4e5f60718293a4b5c6d7e8f01",
        "DS_MEMGRAPH": "a1b2c3d4e5f60718293a4b5c6d7e8f02",
        "DS_SQLITE": "a1b2c3d4e5f60718293a4b5c6d7e8f03",
        "DB_ORACLE": "a1b2c3d4e5f60718293a4b5c6d7e8f04",
    }
    for _old_id, _new_id in _dst_code_map.items():
        _row = _conn._run("SELECT id FROM ontol_datasource_type WHERE id=?", (_old_id,))
        if _row:
            _conn._exec("UPDATE ontol_datasource_type SET code=?, id=? WHERE id=?", (_old_id, _new_id, _old_id))
            _conn._exec("UPDATE ontol_datasource SET ontol_datasource_type_id=? WHERE ontol_datasource_type_id=?", (_new_id, _old_id))

    # ── 专项：dictionary_type → dictionary_type_id ──
    osd_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_scene_dictionary')")]
    if "dictionary_type" in osd_cols and "dictionary_type_id" not in osd_cols:
        _conn._exec("ALTER TABLE ontol_scene_dictionary DROP COLUMN dictionary_type")
    if "dictionary_type_id" not in osd_cols:
        _conn._exec("ALTER TABLE ontol_scene_dictionary ADD COLUMN dictionary_type_id TEXT")

    # ── 专项：translation 翻译字段 ──
    if "translation" not in osd_cols:
        _conn._exec("ALTER TABLE ontol_scene_dictionary ADD COLUMN translation TEXT")

    # ── 专项：dictionary_type parent_id 树形结构 ──
    odt_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_dictionary_type')")]
    if "parent_id" not in odt_cols:
        _conn._exec("ALTER TABLE ontol_dictionary_type ADD COLUMN parent_id TEXT")

    # ── 专项：attr_order ──
    oma_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_model_attr')")]
    if "attr_order" not in oma_cols:
        _conn._exec("ALTER TABLE ontol_model_attr ADD COLUMN attr_order INTEGER NOT NULL DEFAULT 0")

    # ── 专项：ontol_code_config suffix ──
    occ_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_code_config')")]
    if "suffix" not in occ_cols:
        _conn._exec("ALTER TABLE ontol_code_config ADD COLUMN suffix TEXT NOT NULL DEFAULT ''")
    if "current_value" not in occ_cols:
        _conn._exec("ALTER TABLE ontol_code_config ADD COLUMN current_value INTEGER NOT NULL DEFAULT 0")

    # ── ontol_code_config code 唯一索引 ──
    _conn._exec("CREATE UNIQUE INDEX IF NOT EXISTS idx_ontol_code_config_code ON ontol_code_config(code)")

    # ── 长期记忆 user+fact 复合索引 ──
    _conn._exec("CREATE INDEX IF NOT EXISTS idx_long_term_facts_user_key ON ontol_long_term_facts(user_id, fact_key)")
    # ── 情景记忆 user+session 复合索引 ──
    _conn._exec("CREATE INDEX IF NOT EXISTS idx_episodic_memories_user_session ON ontol_episodic_memories(user_id, session_id)")

    # ── 专项：llm_model ──
    olc_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_llm_config')")]
    if "llm_model" not in olc_cols:
        _conn._exec("ALTER TABLE ontol_llm_config ADD COLUMN llm_model TEXT")

    # ── 专项：llm 参数默认值 (temperature / max_tokens / timeout) ── [FEAT] LLM可配超时+温度+Token上限
    if "temperature" not in olc_cols:
        _conn._exec("ALTER TABLE ontol_llm_config ADD COLUMN temperature REAL NOT NULL DEFAULT 0")
    if "max_tokens" not in olc_cols:
        _conn._exec("ALTER TABLE ontol_llm_config ADD COLUMN max_tokens INTEGER NOT NULL DEFAULT 8192")
    if "timeout" not in olc_cols:
        _conn._exec("ALTER TABLE ontol_llm_config ADD COLUMN timeout INTEGER NOT NULL DEFAULT 120")
    if "is_default" not in olc_cols:
        _conn._exec("ALTER TABLE ontol_llm_config ADD COLUMN is_default TEXT NOT NULL DEFAULT '0'")

    # “预设”属于具体模型，不属于模型分类。保留存量分类字段仅作兼容。
    _conn._exec("UPDATE ontol_llm_type_config SET is_system='0' WHERE is_system='1'")
    _conn._exec(
        "UPDATE ontol_llm_config SET is_default='0' "
        "WHERE is_default='1' AND id<>(SELECT id FROM ontol_llm_config "
        "WHERE delete_flag='0' AND is_default='1' ORDER BY create_time LIMIT 1)"
    )
    _conn._exec(
        "UPDATE ontol_llm_config SET is_default='1' "
        "WHERE id=(SELECT id FROM ontol_llm_config "
        "WHERE delete_flag='0' AND is_default!='1' ORDER BY create_time LIMIT 1) "
        "AND NOT EXISTS(SELECT 1 FROM ontol_llm_config WHERE delete_flag='0' AND is_default='1')"
    )

    # ── 专项：关联表 name/code ──
    for tbl in ["ontol_scene_dictionary_relation"]:
        cols = [r["name"] for r in _conn._run(f"PRAGMA table_info('{tbl}')")]
        if "name" not in cols:
            _conn._exec(f"ALTER TABLE {tbl} ADD COLUMN name TEXT NOT NULL DEFAULT ''")
        if "code" not in cols:
            _conn._exec(f"ALTER TABLE {tbl} ADD COLUMN code TEXT NOT NULL DEFAULT ''")
        if "ontol_dictionary_type_id" not in cols:
            _conn._exec(f"ALTER TABLE {tbl} ADD COLUMN ontol_dictionary_type_id TEXT")

    # ── 专项：ontol_model_type (英文简写, 唯一) ── [FEAT] 模型英文简写字段，不可重复
    om_cols3 = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_model')")]
    if "ontol_model_type" not in om_cols3:
        _conn._exec("ALTER TABLE ontol_model ADD COLUMN ontol_model_type TEXT")
        _conn._exec("CREATE UNIQUE INDEX IF NOT EXISTS idx_om_mtype ON ontol_model(ontol_model_type)")

    # ── 专项：attr_mapping ── [FEAT] 属性映射类型：00=本体模板表, 01=领域模板表
    oma_cols2 = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_model_attr')")]
    if "attr_mapping" not in oma_cols2:
        _conn._exec("ALTER TABLE ontol_model_attr ADD COLUMN attr_mapping TEXT NOT NULL DEFAULT '00'")
        _conn._exec("UPDATE ontol_model_attr SET attr_mapping = '00'")

    # ── 专项：attr_format ── [FEAT] 数据格式字段，存储具体数据格式
    oma_cols3 = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_model_attr')")]
    if "attr_format" not in oma_cols3:
        _conn._exec("ALTER TABLE ontol_model_attr ADD COLUMN attr_format TEXT NOT NULL DEFAULT '0'")

    # ── 专项：ds_node_cnt ── [FEAT] 推理机阻断时级联影响下游节点数，0=仅阻断自身
    oma_cols4 = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_model_attr')")]
    if "ds_node_cnt" not in oma_cols4:
        _conn._exec("ALTER TABLE ontol_model_attr ADD COLUMN ds_node_cnt INT NOT NULL DEFAULT 0")

    # ── 专项：attr_example_value ── [FEAT] 示例数据值，字段示例展示
    oma_cols5 = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_model_attr')")]
    if "attr_example_value" not in oma_cols5:
        _conn._exec("ALTER TABLE ontol_model_attr ADD COLUMN attr_example_value TEXT NOT NULL DEFAULT ''")

    oma_columns = {r["name"] for r in _conn._run("PRAGMA table_info('ontol_model_attr')")}
    for column in ("check", "check_val", "check_msg"):
        if column not in oma_columns:
            _conn._exec(f'ALTER TABLE ontol_model_attr ADD COLUMN "{column}" TEXT NOT NULL DEFAULT \'\'')

    # ── 迁移：默认值 → 示例值（原 attr_default_value 内容实为示例，迁到示例值后清空默认值）──
    _conn._exec(
        "UPDATE ontol_model_attr SET attr_example_value = attr_default_value, attr_default_value = '' "
        "WHERE attr_default_value IS NOT NULL AND attr_default_value != ''"
    )

    # ── 迁移：ontol_model_attr db_source → db_dynamic_source（字段重命名，name=动态数据来源） ──
    _conn._exec(
        "UPDATE ontol_model_attr SET code='db_dynamic_source', name='动态数据来源' "
        "WHERE id='M_ROOT_DB_SOURCE' AND code='db_source'"
    )
    # 由模板声明专用编辑器类型；资产页面按该元数据动态选择编辑器。
    _conn._exec(
        "UPDATE ontol_model_attr SET attr_format='dynamic_source' "
        "WHERE id='M_ROOT_DB_SOURCE' AND ontol_model_id='M_ROOT' AND attr_is_system='1'"
    )



    # [FEAT] 数据迁移：ontol_cope_version → ontol_cope_config + ontol_cope_version_relation
    # 旧表 ontol_cope_version 承载了配置+初始节点两层职责，现拆分为两张表
    old_ocv = _conn._run("SELECT name FROM sqlite_master WHERE type='table' AND name='ontol_cope_version'")
    if old_ocv:
        # 1. 迁移配置数据到 ontol_cope_config（不含 init_note_id/init_note_name）
        _conn._exec("""
            INSERT OR IGNORE INTO ontol_cope_config
            (id, name, code, cope_version_status, description, confidence,
             create_time, create_user, update_time, update_user, delete_flag, is_system)
            SELECT id, name, code, cope_version_status, description, confidence,
                   create_time, create_user, update_time, update_user, delete_flag, is_system
            FROM ontol_cope_version
        """)
        # 2. 迁移初始节点数据到 ontol_cope_version_relation
        _conn._exec("""
            INSERT OR IGNORE INTO ontol_cope_version_relation
            (id, ontol_cope_config_id, init_note_id, init_note_name, create_time)
            SELECT id, id, init_note_id, init_note_name, create_time
            FROM ontol_cope_version
            WHERE init_note_id != '' OR init_note_name != ''
        """)
        # 3. 删除旧表
        _conn._exec("DROP TABLE ontol_cope_version")

    # ── 专项：ontol_domain_model 补充字段 ──
    odm_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_domain_model')")]
    if "domain_synonym" not in odm_cols:
        _conn._exec("ALTER TABLE ontol_domain_model ADD COLUMN domain_synonym TEXT")
    if "ontol_model_id" not in odm_cols:
        _conn._exec("ALTER TABLE ontol_domain_model ADD COLUMN ontol_model_id TEXT")
    if "query_variant" not in odm_cols:
        _conn._exec("ALTER TABLE ontol_domain_model ADD COLUMN query_variant TEXT")
    if "db_dynamic_source" not in odm_cols:
        _conn._exec("ALTER TABLE ontol_domain_model ADD COLUMN db_dynamic_source TEXT")
    if "version" not in odm_cols:
        _conn._exec("ALTER TABLE ontol_domain_model ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
    if "domain_parent_relation_type" not in odm_cols:
        raise RuntimeError(
            "ontol_domain_model 缺少 domain_parent_relation_type；"
            "请在明确执行数据迁移时补齐历史关系，服务启动不会推断或重置资产数据"
        )

    relation_col = next(
        r for r in _conn._run("PRAGMA table_info('ontol_domain_model')")
        if r["name"] == "domain_parent_relation_type"
    )
    table_sql_row = _conn._run_one(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='ontol_domain_model'"
    )
    table_sql = (table_sql_row or {}).get("sql") or ""
    has_relation_check = bool(re.search(
        r"CHECK\s*\(\s*domain_parent_relation_type\s+IN\s*\(\s*'R_SUBCLASS_OF'\s*,\s*'R_CONTAINS'\s*\)\s*\)",
        table_sql,
        re.IGNORECASE,
    ))
    needs_relation_schema_upgrade = (
        relation_col["notnull"] != 1
        or relation_col["dflt_value"] is not None
        or not has_relation_check
    )
    if needs_relation_schema_upgrade:
        invalid_relation = _conn._run_one(
            "SELECT id FROM ontol_domain_model "
            "WHERE domain_parent_relation_type NOT IN ('R_SUBCLASS_OF', 'R_CONTAINS') "
            "OR domain_parent_relation_type IS NULL LIMIT 1"
        )
        if invalid_relation:
            raise RuntimeError(
                "ontol_domain_model 存在未显式标注父级关系的历史记录 "
                f"{invalid_relation['id']}；请在明确执行数据迁移时修复，服务启动不会修改资产数据"
            )
        _rebuild_domain_model_parent_relation_contract(_conn._conn)

    # ── 专项：ontol_domain_attr 补充字段 ──
    oda_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_domain_attr')")]
    if "check" not in oda_cols:
        _conn._exec('ALTER TABLE ontol_domain_attr ADD COLUMN "check" TEXT')
    if "check_val" not in oda_cols:
        _conn._exec("ALTER TABLE ontol_domain_attr ADD COLUMN check_val TEXT")
    if "check_msg" not in oda_cols:
        _conn._exec("ALTER TABLE ontol_domain_attr ADD COLUMN check_msg TEXT")

    # ── 迁移：actor 系列表 → feature 系列表 (2026-08-26) ──
    tables = [r["name"] for r in _conn._run("SELECT name FROM sqlite_master WHERE type='table'")]
    # 模板表：ontol_actor_model → ontol_feature_model
    if "ontol_actor_model" in tables and "ontol_feature_model" not in tables:
        _conn._exec("ALTER TABLE ontol_actor_model RENAME TO ontol_feature_model")
    # 字段表：ontol_actor_node / ontol_actor_attr → ontol_feature_attr
    if "ontol_actor_node" in tables and "ontol_feature_attr" not in tables:
        _conn._exec("ALTER TABLE ontol_actor_node RENAME TO ontol_feature_attr")
    elif "ontol_actor_attr" in tables and "ontol_feature_attr" not in tables:
        _conn._exec("ALTER TABLE ontol_actor_attr RENAME TO ontol_feature_attr")
    tables = [r["name"] for r in _conn._run("SELECT name FROM sqlite_master WHERE type='table'")]

    # ── 迁移：feature 系列表列名 actor_* → feature_* (2026-08-28) ──
    if "ontol_feature_model" in tables:
        fm_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_feature_model')")]
        fm_rename_cols = [
            ("actor_parent_id", "feature_parent_id"),
            ("actor_level", "feature_level"),
            ("actor_description", "feature_description"),
            ("actor_synonym", "feature_synonym"),
        ]
        for old_col, new_col in fm_rename_cols:
            if old_col in fm_cols and new_col not in fm_cols:
                _conn._exec(f"ALTER TABLE ontol_feature_model RENAME COLUMN {old_col} TO {new_col}")
                fm_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_feature_model')")]

    if "ontol_feature_attr" in tables:
        fa_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_feature_attr')")]
        if "actor_model_id" in fa_cols and "feature_model_id" not in fa_cols:
            _conn._exec("ALTER TABLE ontol_feature_attr RENAME COLUMN actor_model_id TO feature_model_id")

    # ── 专项：ontol_feature_model 补充字段 ──
    if "ontol_feature_model" in tables:
        oam_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_feature_model')")]
        if "feature_synonym" not in oam_cols:
            _conn._exec("ALTER TABLE ontol_feature_model ADD COLUMN feature_synonym TEXT")
        if "ontol_domain_model_id" not in oam_cols:
            _conn._exec("ALTER TABLE ontol_feature_model ADD COLUMN ontol_domain_model_id TEXT")
        if "db_dynamic_source" not in oam_cols:
            _conn._exec("ALTER TABLE ontol_feature_model ADD COLUMN db_dynamic_source TEXT")
        if "relation_type" not in oam_cols:
            _conn._exec("ALTER TABLE ontol_feature_model ADD COLUMN relation_type TEXT NOT NULL DEFAULT ''")
        if "version" not in oam_cols:
            _conn._exec("ALTER TABLE ontol_feature_model ADD COLUMN version INTEGER NOT NULL DEFAULT 1")

    # ── 专项：ontol_feature_attr 补充字段 ──
    if "ontol_feature_attr" in tables:
        oan_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_feature_attr')")]
        if "order" not in oan_cols:
            _conn._exec("ALTER TABLE ontol_feature_attr ADD COLUMN \"order\" INTEGER NOT NULL DEFAULT 0")
        if "ontol_model_id" not in oan_cols:
            _conn._exec("ALTER TABLE ontol_feature_attr ADD COLUMN ontol_model_id TEXT")

    # ── 迁移：领域表仅保留 M_ENTITY；清理旧特征资产留下的孤儿字段 ──
    # R_ROOT 是关系本体而非业务实体，其边字段归入关系本体字段表。
    _conn._exec(
        "INSERT OR IGNORE INTO ontol_model_attr "
        "(id,ontol_model_id,name,code,attr_data_type,attr_length,attr_digit,"
        "attr_is_only,attr_required,attr_default_value,attr_is_system,attr_order,"
        "attr_desc,attr_format,create_user,create_time,delete_flag) "
        "VALUES ('R_ROOT_WEIGHT_VALUE','R_ROOT','权重','weight_value','DOUBLE','8','2',"
        "'0','0','','1',17,'边的权重值，用于计算不同推理路径的权重比','0','system',datetime('now'),'0')"
    )
    _conn._exec(
        "UPDATE ontol_model_attr SET delete_flag='0' "
        "WHERE id='R_ROOT_WEIGHT_VALUE' AND ontol_model_id='R_ROOT'"
    )
    _conn._exec(
        "INSERT OR IGNORE INTO ontol_model_attr "
        "(id,ontol_model_id,name,code,attr_data_type,attr_length,attr_digit,"
        "attr_is_only,attr_required,attr_default_value,attr_is_system,attr_desc,"
        "create_user,create_time,delete_flag) "
        "SELECT id,'R_ROOT',name,code,attr_data_type,attr_length,attr_digit,"
        "attr_is_only,attr_required,attr_default_value,attr_is_system,attr_desc,"
        "create_user,create_time,delete_flag "
        "FROM ontol_domain_attr WHERE domain_model_id='DM_R_ROOT'"
    )
    _conn._exec("DELETE FROM ontol_domain_attr WHERE domain_model_id='DM_R_ROOT'")
    _conn._exec("DELETE FROM ontol_domain_model WHERE id='DM_R_ROOT'")
    _conn._exec(
        "DELETE FROM ontol_feature_attr WHERE feature_model_id NOT IN "
        "(SELECT id FROM ontol_feature_model WHERE delete_flag='0')"
    )
    # source_id 按图空间解释：原始基线使用资产 UUID/关系键，副本保留 int64 雪花追溯值。
    _conn._exec(
        "UPDATE ontol_model_attr SET name='溯源ID', attr_data_type='VARCHAR', attr_length='64', "
        "attr_desc='原始基线为本体资产 UUID 或稳定资产关系键；副本为原始图元素 snowflake_id（INT）' "
        "WHERE id IN ('M_ROOT_SOURCE_ID', 'R_ROOT_SOURCE_ID')"
    )

    # ── 专项：ontol_cope_config 补充字段（推演模式 + 最大深度）──
    occ_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_cope_config')")]
    if "cope_mode" not in occ_cols:
        _conn._exec("ALTER TABLE ontol_cope_config ADD COLUMN cope_mode TEXT NOT NULL DEFAULT '02'")
    if "max_depth" not in occ_cols:
        _conn._exec("ALTER TABLE ontol_cope_config ADD COLUMN max_depth INT NOT NULL DEFAULT 10")
    if "precondition" not in occ_cols:
        _conn._exec("ALTER TABLE ontol_cope_config ADD COLUMN precondition TEXT NOT NULL DEFAULT ''")
    if "weight_mode" not in occ_cols:
        _conn._exec("ALTER TABLE ontol_cope_config ADD COLUMN weight_mode TEXT NOT NULL DEFAULT 'highest'")

    # ── 专项：ontol_situation_cope_config 补充字段（前置条件 + 权重模式）──
    oscc_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_situation_cope_config')")]
    if "precondition" not in oscc_cols:
        _conn._exec("ALTER TABLE ontol_situation_cope_config ADD COLUMN precondition TEXT NOT NULL DEFAULT ''")
    if "weight_mode" not in oscc_cols:
        _conn._exec("ALTER TABLE ontol_situation_cope_config ADD COLUMN weight_mode TEXT NOT NULL DEFAULT 'highest'")

    # ── 专项：ontol_cope_version_relation 补充字段 ──
    ocvr_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_cope_version_relation')")]
    if "target_note_id" not in ocvr_cols:
        _conn._exec("ALTER TABLE ontol_cope_version_relation ADD COLUMN target_note_id TEXT NOT NULL DEFAULT ''")
    if "target_note_name" not in ocvr_cols:
        _conn._exec("ALTER TABLE ontol_cope_version_relation ADD COLUMN target_note_name TEXT NOT NULL DEFAULT ''")
    if "init_rel_id" not in ocvr_cols:
        _conn._exec("ALTER TABLE ontol_cope_version_relation ADD COLUMN init_rel_id TEXT NOT NULL DEFAULT ''")
    if "init_rel_name" not in ocvr_cols:
        _conn._exec("ALTER TABLE ontol_cope_version_relation ADD COLUMN init_rel_name TEXT NOT NULL DEFAULT ''")

    # ═══════════════════════════════════════════════════════════
    # 索引
    # ═══════════════════════════════════════════════════════════
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_om_parent ON ontol_model(ontol_parent_id)",
        "CREATE INDEX IF NOT EXISTS idx_om_type   ON ontol_model(ontol_data_type)",
        "CREATE INDEX IF NOT EXISTS idx_om_del    ON ontol_model(delete_flag)",
        "CREATE INDEX IF NOT EXISTS idx_oma_mid   ON ontol_model_attr(ontol_model_id)",
        "CREATE INDEX IF NOT EXISTS idx_oma_del   ON ontol_model_attr(delete_flag)",
    ]:
        _conn._exec(idx_sql)

    _conn._exec(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_om_code_active "
        "ON ontol_model(code) WHERE delete_flag = '0'"
    )

    # [FIX] 移除全局 code 唯一索引 — 不同模型允许同 code（已有同模型内唯一索引 idx_oma_model_code_active）
    # _conn._exec(
    #     "CREATE UNIQUE INDEX IF NOT EXISTS idx_oma_code_active "
    #     "ON ontol_model_attr(code) WHERE delete_flag = '0'"
    # )

    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_oms_del ON ontol_model_scene(delete_flag)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_osc_code_active ON ontol_model_scene(code) WHERE delete_flag='0' AND code IS NOT NULL AND code != ''",
    ]:
        _conn._exec(idx_sql)

    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_osp_scene ON ontol_scene_prompt(scene_id)",
        "CREATE INDEX IF NOT EXISTS idx_osp_del   ON ontol_scene_prompt(delete_flag)",
    ]:
        _conn._exec(idx_sql)

    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_osd_scene ON ontol_scene_dictionary(scene_id)",
        "CREATE INDEX IF NOT EXISTS idx_osd_del   ON ontol_scene_dictionary(delete_flag)",
    ]:
        _conn._exec(idx_sql)
    _conn._exec(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_osd_code_active "
        "ON ontol_scene_dictionary(code) WHERE delete_flag='0' AND code IS NOT NULL AND code != ''"
    )

    _conn._exec("CREATE INDEX IF NOT EXISTS idx_odt_parent ON ontol_dictionary_type(parent_id)")
    _conn._exec("CREATE INDEX IF NOT EXISTS idx_odt_del ON ontol_dictionary_type(delete_flag)")

    _conn._exec("CREATE INDEX IF NOT EXISTS idx_odst_del ON ontol_datasource_type(delete_flag)")
    _conn._exec(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_odst_name_active "
        "ON ontol_datasource_type(name) WHERE delete_flag = '0'"
    )
    _conn._exec(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_ods_code_active "
        "ON ontol_datasource(code) WHERE code IS NOT NULL AND code != ''"
    )

    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_odsl_dsid ON ontol_datasource_log(ontol_datasource_id)",
        "CREATE INDEX IF NOT EXISTS idx_odsl_biz   ON ontol_datasource_log(biz_id)",
        "CREATE INDEX IF NOT EXISTS idx_odsl_batch ON ontol_datasource_log(batch_no)",
        "CREATE INDEX IF NOT EXISTS idx_odsl_time  ON ontol_datasource_log(create_time)",
    ]:
        _conn._exec(idx_sql)

    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_osdr_scene ON ontol_scene_dictionary_relation(scene_id)",
        "CREATE INDEX IF NOT EXISTS idx_osdr_type  ON ontol_scene_dictionary_relation(ontol_dictionary_type_id)",
        "CREATE INDEX IF NOT EXISTS idx_osdr_del   ON ontol_scene_dictionary_relation(delete_flag)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_osdr_code_active ON ontol_scene_dictionary_relation(code) WHERE delete_flag = '0' AND code IS NOT NULL AND code != ''",
    ]:
        _conn._exec(idx_sql)

    # ── 语义翻译/分类索引 ──
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_osmt_del ON ontol_semantic_mapping_type(delete_flag)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_osmt_code_active ON ontol_semantic_mapping_type(code) WHERE delete_flag = '0' AND code IS NOT NULL AND code != ''",
        "CREATE INDEX IF NOT EXISTS idx_osm_scene ON ontol_semantic_mapping(scene_id)",
        "CREATE INDEX IF NOT EXISTS idx_osm_type  ON ontol_semantic_mapping(dictionary_type_id)",
        "CREATE INDEX IF NOT EXISTS idx_osm_del   ON ontol_semantic_mapping(delete_flag)",
        "CREATE INDEX IF NOT EXISTS idx_ossr_scene ON ontol_scene_semantic_relation(scene_id)",
        "CREATE INDEX IF NOT EXISTS idx_ossr_type  ON ontol_scene_semantic_relation(semantic_mapping_type_id)",
        "CREATE INDEX IF NOT EXISTS idx_ossr_del   ON ontol_scene_semantic_relation(delete_flag)",
    ]:
        _conn._exec(idx_sql)

    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_olc_type ON ontol_llm_config(llm_type_config_id)",
        "CREATE INDEX IF NOT EXISTS idx_olc_del  ON ontol_llm_config(delete_flag)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_olc_single_default ON ontol_llm_config(is_default) WHERE is_default='1' AND delete_flag='0'",
    ]:
        _conn._exec(idx_sql)

    _conn._exec("CREATE INDEX IF NOT EXISTS idx_oltc_del ON ontol_llm_type_config(delete_flag)")

    _conn._exec(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_ofunc_code_active "
        "ON ontol_dynamic_api(code) WHERE delete_flag = '0'"
    )
    _conn._exec("CREATE INDEX IF NOT EXISTS idx_ofunc_del ON ontol_dynamic_api(delete_flag)")

    _conn._exec("CREATE INDEX IF NOT EXISTS idx_occ_del ON ontol_cope_config(delete_flag)")

    _conn._exec("CREATE INDEX IF NOT EXISTS idx_ocvr_del ON ontol_cope_version_relation(delete_flag)")

    _conn._exec("CREATE INDEX IF NOT EXISTS idx_occvr_chat ON ontol_chat_cope_version_relation(chat_id)")
    _conn._exec("CREATE INDEX IF NOT EXISTS idx_occvr_cope ON ontol_chat_cope_version_relation(cope_version_id)")
    _conn._exec("CREATE INDEX IF NOT EXISTS idx_occvr_del ON ontol_chat_cope_version_relation(delete_flag)")

    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_orr_scene_time ON ontol_runtime_run(scene_id, create_time)",
        "CREATE INDEX IF NOT EXISTS idx_orr_chat_time ON ontol_runtime_run(chat_id, create_time)",
        "CREATE INDEX IF NOT EXISTS idx_orr_status_time ON ontol_runtime_run(status, create_time)",
        "CREATE INDEX IF NOT EXISTS idx_orl_run_sequence ON ontol_runtime_log(run_id, sequence_no)",
        "CREATE INDEX IF NOT EXISTS idx_orl_scene_category_time ON ontol_runtime_log(scene_id, category, create_time)",
        "CREATE INDEX IF NOT EXISTS idx_orl_chat_time ON ontol_runtime_log(chat_id, create_time)",
    ]:
        _conn._exec(idx_sql)

    # ── ontol_audit_log 索引 ──
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_oal_node    ON ontol_audit_log(node_id)",
        "CREATE INDEX IF NOT EXISTS idx_oal_batch   ON ontol_audit_log(batch_id)",
        "CREATE INDEX IF NOT EXISTS idx_oal_status  ON ontol_audit_log(audit_status)",
        "CREATE INDEX IF NOT EXISTS idx_oal_time    ON ontol_audit_log(create_time)",
        "CREATE INDEX IF NOT EXISTS idx_oal_reviewer ON ontol_audit_log(reviewer_id)",
        "CREATE INDEX IF NOT EXISTS idx_oal_trigger ON ontol_audit_log(trigger_source)",
        "CREATE INDEX IF NOT EXISTS idx_oal_del     ON ontol_audit_log(delete_flag)",
    ]:
        _conn._exec(idx_sql)

    # ── ontol_domain_model 索引 ──
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_odm_parent ON ontol_domain_model(domain_parent_id)",
        "CREATE INDEX IF NOT EXISTS idx_odm_del    ON ontol_domain_model(delete_flag)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_odm_code ON ontol_domain_model(code)"
    ]:
        _conn._exec(idx_sql)

    # ── ontol_domain_attr 索引 ──
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_oda_domain ON ontol_domain_attr(domain_model_id)",
        "CREATE INDEX IF NOT EXISTS idx_oda_del    ON ontol_domain_attr(delete_flag)",
    ]:
        _conn._exec(idx_sql)

    # ── ontol_feature_model 索引 ──
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_oam_parent ON ontol_feature_model(feature_parent_id)",
        "CREATE INDEX IF NOT EXISTS idx_oam_del    ON ontol_feature_model(delete_flag)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_oam_code ON ontol_feature_model(code)"
    ]:
        _conn._exec(idx_sql)

    # ── ontol_feature_attr 索引 ──
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_oaa_actor ON ontol_feature_attr(feature_model_id)",
        "CREATE INDEX IF NOT EXISTS idx_oaa_del    ON ontol_feature_attr(delete_flag)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_oaa_feature_code_active "
        "ON ontol_feature_attr(feature_model_id, code) WHERE delete_flag='0'",
    ]:
        _conn._exec(idx_sql)

    # ── ontol_task 索引 ── [FEAT] 数据管道表索引
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_ot_status ON ontol_task(status)",
        "CREATE INDEX IF NOT EXISTS idx_ot_priority ON ontol_task(priority)",
        "CREATE INDEX IF NOT EXISTS idx_ot_sort ON ontol_task(sort_order)",
        "CREATE INDEX IF NOT EXISTS idx_ot_del ON ontol_task(delete_flag)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_ot_code_active ON ontol_task(code) WHERE delete_flag='0' AND code IS NOT NULL AND code != ''",
    ]:
        _conn._exec(idx_sql)

    # ── ontol_project_management 索引 ── [FEAT] 项目管理表索引
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_opm_del ON ontol_project_management(delete_flag)",
        "CREATE INDEX IF NOT EXISTS idx_opm_status ON ontol_project_management(status)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_opm_code ON ontol_project_management(code) WHERE delete_flag='0' AND code IS NOT NULL AND code != ''",
    ]:
        _conn._exec(idx_sql)

    # ── ontol_project_role_relation 索引 ── [FEAT] 项目-角色绑定表索引
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_oprr_del ON ontol_project_role_relation(delete_flag)",
        "CREATE INDEX IF NOT EXISTS idx_oprr_project ON ontol_project_role_relation(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_oprr_role ON ontol_project_role_relation(role_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_oprr_pid_rid ON ontol_project_role_relation(project_id, role_id) WHERE delete_flag='0'",
    ]:
        _conn._exec(idx_sql)

    # ── ontol_scheduled_jobs 索引 ── [FEAT] 定时任务调度表索引
    for idx_sql in [
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_osj_task_name ON ontol_scheduled_jobs(task_name)",
        "CREATE INDEX IF NOT EXISTS idx_osj_active ON ontol_scheduled_jobs(is_active)",
    ]:
        _conn._exec(idx_sql)

    # ── ontol_task_flow / nodes / edges 索引 ── [FEAT] 任务编排索引
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_otf_task ON ontol_task_flow(ontol_task_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_otf_key ON ontol_task_flow(flow_key)",
        "CREATE INDEX IF NOT EXISTS idx_otn_flow ON ontol_task_nodes(flow_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_otn_node ON ontol_task_nodes(flow_id, node_id)",
        "CREATE INDEX IF NOT EXISTS idx_ote_flow ON ontol_task_edges(flow_id)",
        "CREATE INDEX IF NOT EXISTS idx_ote_source ON ontol_task_edges(source_node_id)",
        "CREATE INDEX IF NOT EXISTS idx_ote_target ON ontol_task_edges(target_node_id)",
    ]:
        _conn._exec(idx_sql)

    # ── 迁移：ontol_task_execution id INTEGER→TEXT ──
    exe_id_type = _conn._run("PRAGMA table_info('ontol_task_execution')")
    if exe_id_type and exe_id_type[0].get("type", "").upper() == "INTEGER":
        _conn._exec("ALTER TABLE ontol_task_execution RENAME TO ontol_task_execution_old")
        _conn._exec("""
            CREATE TABLE ontol_task_execution (
                id              TEXT PRIMARY KEY,
                task_id         TEXT    NOT NULL,
                flow_id         INTEGER NOT NULL,
                trigger_user_id TEXT    NOT NULL DEFAULT '',
                start_time      TEXT    NOT NULL DEFAULT (datetime('now')),
                end_time        TEXT,
                status          INTEGER NOT NULL DEFAULT 0,
                error_message   TEXT    NOT NULL DEFAULT '',
                created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
                updated_at      TEXT    NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (flow_id) REFERENCES ontol_task_flow(id) ON DELETE CASCADE
            )
        """)
        _conn._exec("INSERT INTO ontol_task_execution SELECT CAST(id AS TEXT),task_id,flow_id,trigger_user_id,start_time,end_time,status,error_message,created_at,updated_at FROM ontol_task_execution_old")
        _conn._exec("DROP TABLE ontol_task_execution_old")

    # ── 迁移：ontol_task_node_execution id/execution_id INTEGER→TEXT ──
    nxe_id_type = _conn._run("PRAGMA table_info('ontol_task_node_execution')")
    if nxe_id_type and nxe_id_type[0].get("type", "").upper() == "INTEGER":
        _conn._exec("ALTER TABLE ontol_task_node_execution RENAME TO ontol_task_node_execution_old")
        _conn._exec("""
            CREATE TABLE ontol_task_node_execution (
                id              TEXT PRIMARY KEY,
                execution_id    TEXT    NOT NULL,
                node_id         INTEGER NOT NULL,
                status          INTEGER NOT NULL DEFAULT 0,
                input_data      TEXT    NOT NULL DEFAULT '{}',
                output_data     TEXT    NOT NULL DEFAULT '{}',
                start_time      TEXT,
                end_time        TEXT,
                created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
                updated_at      TEXT    NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (node_id) REFERENCES ontol_task_nodes(id) ON DELETE CASCADE
            )
        """)
        _conn._exec("INSERT INTO ontol_task_node_execution SELECT CAST(id AS TEXT),CAST(execution_id AS TEXT),node_id,status,input_data,output_data,start_time,end_time,created_at,updated_at FROM ontol_task_node_execution_old")
        _conn._exec("DROP TABLE ontol_task_node_execution_old")

    # ── ontol_task_execution / ontol_task_node_execution 索引 ── [FEAT] 任务执行日志索引
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_otxe_task ON ontol_task_execution(task_id)",
        "CREATE INDEX IF NOT EXISTS idx_otxe_flow ON ontol_task_execution(flow_id)",
        "CREATE INDEX IF NOT EXISTS idx_otxe_status ON ontol_task_execution(status)",
        "CREATE INDEX IF NOT EXISTS idx_otxne_exe ON ontol_task_node_execution(execution_id)",
        "CREATE INDEX IF NOT EXISTS idx_otxne_node ON ontol_task_node_execution(node_id)",
        "CREATE INDEX IF NOT EXISTS idx_otxne_status ON ontol_task_node_execution(status)",
    ]:
        _conn._exec(idx_sql)

    # ── ontol_task_node_type 索引 ── [FEAT] 节点类型定义表索引
    for idx_sql in [
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_otnt_code ON ontol_task_node_type(code)",
        "CREATE INDEX IF NOT EXISTS idx_otnt_ftype ON ontol_task_node_type(flow_type)",
        "CREATE INDEX IF NOT EXISTS idx_otnt_sort ON ontol_task_node_type(sort_order)",
    ]:
        _conn._exec(idx_sql)

    # ── ontol_task_node_config 索引 ── [FEAT] 节点配置表索引
    for idx_sql in [
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_otnc_node ON ontol_task_node_config(flow_node_id)",
        "CREATE INDEX IF NOT EXISTS idx_otnc_type ON ontol_task_node_config(config_type)",
    ]:
        _conn._exec(idx_sql)

    # ── ontol_char_scene_relation 迁移：chart_id → chat_id ──
    # 表不存在则建表（用 chat_id），存在有 chart_id 则重建
    ocsv_exists = _conn._run("SELECT name FROM sqlite_master WHERE type='table' AND name='ontol_char_scene_relation'")
    if ocsv_exists:
        ocsv_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_char_scene_relation')")]
        if "chart_id" in ocsv_cols and "chat_id" not in ocsv_cols:
            _conn._exec("CREATE TABLE ontol_char_scene_relation_new ("
                         "id TEXT PRIMARY KEY, chat_id TEXT NOT NULL DEFAULT '', scene_id TEXT, "
                         "create_user TEXT, create_time TEXT, delete_flag TEXT)")
            _conn._exec("INSERT INTO ontol_char_scene_relation_new SELECT id, chart_id, scene_id, create_user, create_time, delete_flag FROM ontol_char_scene_relation")
            _conn._exec("DROP TABLE ontol_char_scene_relation")
            _conn._exec("ALTER TABLE ontol_char_scene_relation_new RENAME TO ontol_char_scene_relation")
    else:
        _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_char_scene_relation (
            id                             TEXT    PRIMARY KEY,
            chat_id                        TEXT    NOT NULL DEFAULT '',
            scene_id                       TEXT    NOT NULL DEFAULT '',
            create_id                      TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT ''
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_cope_change_detail (
            id                             TEXT    PRIMARY KEY,
            log_id                         TEXT    NOT NULL DEFAULT '',
            node_sf                        TEXT    NOT NULL DEFAULT '',
            node_name                      TEXT    NOT NULL DEFAULT '',
            field_name                     TEXT    NOT NULL DEFAULT '',
            old_value                      TEXT    NOT NULL DEFAULT '',
            new_value                      TEXT    NOT NULL DEFAULT '',
            change_kind                    TEXT    NOT NULL DEFAULT 'modified',
            sort_order                     INTEGER NOT NULL DEFAULT 0,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_cope_change_log (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            cope_id                        TEXT    NOT NULL DEFAULT '',
            cope_name                      TEXT    NOT NULL DEFAULT '',
            change_type                    TEXT    NOT NULL DEFAULT '00',
            description                    TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_data_his (
            id                             TEXT    PRIMARY KEY,
            node_id                        TEXT    NOT NULL DEFAULT '',
            context                        TEXT    NOT NULL DEFAULT '',
            create_id                      TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_model_change_detail (
            id                             TEXT    PRIMARY KEY,
            log_id                         TEXT    NOT NULL DEFAULT '',
            field_name                     TEXT    NOT NULL DEFAULT '',
            field_label                    TEXT    NOT NULL DEFAULT '',
            old_value                      TEXT    NOT NULL DEFAULT '',
            new_value                      TEXT    NOT NULL DEFAULT '',
            change_kind                    TEXT    NOT NULL DEFAULT 'modified',
            sort_order                     INTEGER NOT NULL DEFAULT 0,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_model_change_log (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            model_id                       TEXT    NOT NULL DEFAULT '',
            model_name                     TEXT    NOT NULL DEFAULT '',
            change_type                    TEXT    NOT NULL DEFAULT '00',
            description                    TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_node_scene_relation (
            id                             TEXT    PRIMARY KEY,
            scene_id                       TEXT    NOT NULL DEFAULT '',
            scene_desc                     TEXT    NOT NULL DEFAULT '',
            create_id                      TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_pipeline_canvas_change_detail (
            id                             TEXT    PRIMARY KEY,
            log_id                         TEXT    NOT NULL DEFAULT '',
            field_name                     TEXT    NOT NULL DEFAULT '',
            field_label                    TEXT    NOT NULL DEFAULT '',
            old_value                      TEXT    NOT NULL DEFAULT '',
            new_value                      TEXT    NOT NULL DEFAULT '',
            change_kind                    TEXT    NOT NULL DEFAULT 'modified',
            sort_order                     INTEGER NOT NULL DEFAULT 0,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_pipeline_canvas_change_log (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            pipeline_id                    TEXT    NOT NULL DEFAULT '',
            pipeline_name                  TEXT    NOT NULL DEFAULT '',
            change_type                    TEXT    NOT NULL DEFAULT '00',
            description                    TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_pipeline_change_detail (
            id                             TEXT    PRIMARY KEY,
            log_id                         TEXT    NOT NULL DEFAULT '',
            field_name                     TEXT    NOT NULL DEFAULT '',
            field_label                    TEXT    NOT NULL DEFAULT '',
            old_value                      TEXT    NOT NULL DEFAULT '',
            new_value                      TEXT    NOT NULL DEFAULT '',
            change_kind                    TEXT    NOT NULL DEFAULT 'modified',
            sort_order                     INTEGER NOT NULL DEFAULT 0,
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_pipeline_change_log (
            id                             TEXT    PRIMARY KEY,
            name                           TEXT    NOT NULL DEFAULT '',
            pipeline_id                    TEXT    NOT NULL DEFAULT '',
            pipeline_name                  TEXT    NOT NULL DEFAULT '',
            change_type                    TEXT    NOT NULL DEFAULT '00',
            description                    TEXT    NOT NULL DEFAULT '',
            create_time                    TEXT    NOT NULL DEFAULT (datetime('now')),
            create_user                    TEXT    NOT NULL DEFAULT '',
            update_time                    TEXT    NOT NULL DEFAULT '',
            update_user                    TEXT    NOT NULL DEFAULT '',
            delete_flag                    TEXT    NOT NULL DEFAULT '0',
            is_system                      TEXT    NOT NULL DEFAULT '0'
        )""")

    # ── 本体治理：发布快照、受控规则、推理证据 ──
    # 快照与证据均为 append-only 记录。现有本体表不做破坏性变更。
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_ontology_release (
            id                             TEXT PRIMARY KEY,
            version                        INTEGER NOT NULL UNIQUE,
            name                           TEXT NOT NULL DEFAULT '',
            description                    TEXT NOT NULL DEFAULT '',
            status                         TEXT NOT NULL DEFAULT 'DRAFT',
            snapshot_json                  TEXT NOT NULL DEFAULT '{}',
            snapshot_sha256                TEXT NOT NULL DEFAULT '',
            created_at                     TEXT NOT NULL DEFAULT (datetime('now')),
            created_by                     TEXT NOT NULL DEFAULT '',
            approved_at                    TEXT NOT NULL DEFAULT '',
            approved_by                    TEXT NOT NULL DEFAULT '',
            published_at                   TEXT NOT NULL DEFAULT '',
            published_by                   TEXT NOT NULL DEFAULT '',
            deprecated_at                  TEXT NOT NULL DEFAULT '',
            deprecated_by                  TEXT NOT NULL DEFAULT '',
            gate_status                    TEXT NOT NULL DEFAULT '',
            gate_snapshot_sha256           TEXT NOT NULL DEFAULT '',
            gate_rules_sha256              TEXT NOT NULL DEFAULT '',
            gate_graph_fingerprint         TEXT NOT NULL DEFAULT '',
            gate_checked_at                TEXT NOT NULL DEFAULT '',
            gate_engine_version            TEXT NOT NULL DEFAULT '',
            gate_report_json               TEXT NOT NULL DEFAULT '{}'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_governance_rule (
            id                             TEXT PRIMARY KEY,
            rule_key                       TEXT NOT NULL DEFAULT '',
            version                        INTEGER NOT NULL DEFAULT 1,
            name                           TEXT NOT NULL DEFAULT '',
            description                    TEXT NOT NULL DEFAULT '',
            category                       TEXT NOT NULL DEFAULT 'METADATA',
            status                         TEXT NOT NULL DEFAULT 'DRAFT',
            definition_json                TEXT NOT NULL DEFAULT '{}',
            test_cases_json                TEXT NOT NULL DEFAULT '[]',
            checksum                       TEXT NOT NULL DEFAULT '',
            created_at                     TEXT NOT NULL DEFAULT (datetime('now')),
            created_by                     TEXT NOT NULL DEFAULT '',
            approved_at                    TEXT NOT NULL DEFAULT '',
            approved_by                    TEXT NOT NULL DEFAULT '',
            published_at                   TEXT NOT NULL DEFAULT '',
            published_by                   TEXT NOT NULL DEFAULT '',
            test_status                    TEXT NOT NULL DEFAULT '',
            test_checksum                  TEXT NOT NULL DEFAULT '',
            tested_at                      TEXT NOT NULL DEFAULT '',
            test_engine_version            TEXT NOT NULL DEFAULT '',
            test_report_json               TEXT NOT NULL DEFAULT '{}'
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_inference_run (
            id                             TEXT PRIMARY KEY,
            engine                         TEXT NOT NULL DEFAULT '',
            scene_id                       TEXT NOT NULL DEFAULT '',
            copy_version                   TEXT NOT NULL DEFAULT '',
            release_id                     TEXT NOT NULL DEFAULT '',
            request_json                   TEXT NOT NULL DEFAULT '{}',
            status                         TEXT NOT NULL DEFAULT 'RUNNING',
            started_at                     TEXT NOT NULL DEFAULT (datetime('now')),
            finished_at                    TEXT NOT NULL DEFAULT '',
            event_count                    INTEGER NOT NULL DEFAULT 0,
            error_message                  TEXT NOT NULL DEFAULT ''
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_inference_proof (
            id                             TEXT PRIMARY KEY,
            run_id                         TEXT NOT NULL DEFAULT '',
            sequence_no                    INTEGER NOT NULL DEFAULT 0,
            step                           INTEGER NOT NULL DEFAULT 0,
            event_type                     TEXT NOT NULL DEFAULT '',
            message                        TEXT NOT NULL DEFAULT '',
            evidence_json                  TEXT NOT NULL DEFAULT '{}',
            created_at                     TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(run_id, sequence_no)
        )""")
    # ── MCP 服务注册 / 发现目录 / 操作审计 ──
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_mcp_server (
            id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, description TEXT NOT NULL DEFAULT '',
            transport TEXT NOT NULL DEFAULT 'sse', endpoint TEXT NOT NULL DEFAULT '', command TEXT NOT NULL DEFAULT '',
            args_json TEXT NOT NULL DEFAULT '[]', headers_cipher TEXT NOT NULL DEFAULT '', env_cipher TEXT NOT NULL DEFAULT '',
            working_directory TEXT NOT NULL DEFAULT '', timeout_seconds INTEGER NOT NULL DEFAULT 30,
            retry_count INTEGER NOT NULL DEFAULT 3, retry_delay REAL NOT NULL DEFAULT 1, enabled INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL DEFAULT 'unknown', last_checked_at TEXT NOT NULL DEFAULT '', last_error TEXT NOT NULL DEFAULT '',
            tool_name_prefix INTEGER NOT NULL DEFAULT 1, tool_whitelist_json TEXT NOT NULL DEFAULT '[]',
            tool_blacklist_json TEXT NOT NULL DEFAULT '[]', discovery_completed INTEGER NOT NULL DEFAULT 0,
            deleted_at TEXT NOT NULL DEFAULT '', deleted_by TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')), updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_mcp_tool (
            id TEXT PRIMARY KEY, server_id TEXT NOT NULL, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
            input_schema_json TEXT NOT NULL DEFAULT '{}', annotations_json TEXT NOT NULL DEFAULT '{}', enabled INTEGER NOT NULL DEFAULT 1,
            discovered_at TEXT NOT NULL DEFAULT (datetime('now')), updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(server_id, name), FOREIGN KEY(server_id) REFERENCES ontol_mcp_server(id) ON DELETE CASCADE
        )""")
    _conn._exec("""
        CREATE TABLE IF NOT EXISTS ontol_mcp_audit_log (
            id TEXT PRIMARY KEY, server_id TEXT NOT NULL, actor_id TEXT NOT NULL DEFAULT '', actor_ip TEXT NOT NULL DEFAULT '',
            action TEXT NOT NULL, status TEXT NOT NULL, message TEXT NOT NULL DEFAULT '', duration_ms INTEGER NOT NULL DEFAULT 0, details_json TEXT NOT NULL DEFAULT '{}',
            create_time TEXT NOT NULL DEFAULT (datetime('now')), FOREIGN KEY(server_id) REFERENCES ontol_mcp_server(id) ON DELETE CASCADE
        )""")
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_oor_status_version ON ontol_ontology_release(status, version DESC)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_ogr_key_version ON ontol_governance_rule(rule_key, version)",
        "CREATE INDEX IF NOT EXISTS idx_oir_started_at ON ontol_inference_run(started_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_oip_run_seq ON ontol_inference_proof(run_id, sequence_no)",
        "CREATE INDEX IF NOT EXISTS idx_mcp_tool_server ON ontol_mcp_tool(server_id, enabled)",
        "CREATE INDEX IF NOT EXISTS idx_mcp_audit_server_time ON ontol_mcp_audit_log(server_id, create_time DESC)",
    ]:
        _conn._exec(idx_sql)
    # 已部署实例的幂等升级。CREATE TABLE IF NOT EXISTS 不会补新增列。
    mcp_server_cols = {row["name"] for row in _conn._run("PRAGMA table_info('ontol_mcp_server')")}
    for col, spec in [
        ("discovery_completed", "INTEGER NOT NULL DEFAULT 0"),
        ("deleted_at", "TEXT NOT NULL DEFAULT ''"),
        ("deleted_by", "TEXT NOT NULL DEFAULT ''"),
    ]:
        if col not in mcp_server_cols:
            _conn._exec(f"ALTER TABLE ontol_mcp_server ADD COLUMN {col} {spec}")
    mcp_audit_cols = {row["name"] for row in _conn._run("PRAGMA table_info('ontol_mcp_audit_log')")}
    for col, spec in [("actor_id", "TEXT NOT NULL DEFAULT ''"), ("actor_ip", "TEXT NOT NULL DEFAULT ''")]:
        if col not in mcp_audit_cols:
            _conn._exec(f"ALTER TABLE ontol_mcp_audit_log ADD COLUMN {col} {spec}")
    release_cols = {row["name"] for row in _conn._run("PRAGMA table_info('ontol_ontology_release')")}
    for col, spec in [
        ("gate_status", "TEXT NOT NULL DEFAULT ''"),
        ("gate_snapshot_sha256", "TEXT NOT NULL DEFAULT ''"),
        ("gate_rules_sha256", "TEXT NOT NULL DEFAULT ''"),
        ("gate_graph_fingerprint", "TEXT NOT NULL DEFAULT ''"),
        ("gate_checked_at", "TEXT NOT NULL DEFAULT ''"),
        ("gate_engine_version", "TEXT NOT NULL DEFAULT ''"),
        ("gate_report_json", "TEXT NOT NULL DEFAULT '{}'")
    ]:
        if col not in release_cols:
            _conn._exec(f"ALTER TABLE ontol_ontology_release ADD COLUMN {col} {spec}")
    rule_cols = {row["name"] for row in _conn._run("PRAGMA table_info('ontol_governance_rule')")}
    for col, spec in [
        ("test_status", "TEXT NOT NULL DEFAULT ''"),
        ("test_checksum", "TEXT NOT NULL DEFAULT ''"),
        ("tested_at", "TEXT NOT NULL DEFAULT ''"),
        ("test_engine_version", "TEXT NOT NULL DEFAULT ''"),
        ("test_report_json", "TEXT NOT NULL DEFAULT '{}'")
    ]:
        if col not in rule_cols:
            _conn._exec(f"ALTER TABLE ontol_governance_rule ADD COLUMN {col} {spec}")
    _conn._exec("""
        CREATE TRIGGER IF NOT EXISTS trg_oor_snapshot_immutable
        BEFORE UPDATE OF snapshot_json, snapshot_sha256 ON ontol_ontology_release
        BEGIN SELECT RAISE(ABORT, 'ontology release snapshot is immutable'); END
    """)
    _conn._exec("""
        CREATE TRIGGER IF NOT EXISTS trg_oor_no_delete
        BEFORE DELETE ON ontol_ontology_release
        BEGIN SELECT RAISE(ABORT, 'ontology releases are append-only'); END
    """)
    _conn._exec("""
        CREATE TRIGGER IF NOT EXISTS trg_ogr_definition_immutable
        BEFORE UPDATE OF definition_json, test_cases_json, checksum ON ontol_governance_rule
        BEGIN SELECT RAISE(ABORT, 'governance rule versions are immutable'); END
    """)
    _conn._exec("""
        CREATE TRIGGER IF NOT EXISTS trg_ogr_no_delete
        BEFORE DELETE ON ontol_governance_rule
        BEGIN SELECT RAISE(ABORT, 'governance rule versions are append-only'); END
    """)

    # ── ontol_upload_log 迁移：新列补全 ──
    oul_cols = [r["name"] for r in _conn._run("PRAGMA table_info('ontol_upload_log')")]
    for col_def in [
        ("current_step",      "TEXT NOT NULL DEFAULT 'uploaded'"),
        ("step_upload_status", "TEXT NOT NULL DEFAULT 'pending'"),
        ("step_upload_msg",    "TEXT NOT NULL DEFAULT ''"),
        ("step_parse_status",  "TEXT NOT NULL DEFAULT 'pending'"),
        ("step_parse_duration_ms", "INTEGER NOT NULL DEFAULT 0"),
        ("step_parse_msg",     "TEXT NOT NULL DEFAULT ''"),
        ("step_fill_status",   "TEXT NOT NULL DEFAULT 'pending'"),
        ("step_fill_duration_ms",  "INTEGER NOT NULL DEFAULT 0"),
        ("step_fill_msg",      "TEXT NOT NULL DEFAULT ''"),
        ("step_import_status", "TEXT NOT NULL DEFAULT 'pending'"),
        ("step_import_duration_ms","INTEGER NOT NULL DEFAULT 0"),
        ("step_import_msg",    "TEXT NOT NULL DEFAULT ''"),
        ("import_progress",    "TEXT NOT NULL DEFAULT '{}'"),
        ("parse_snapshot",     "TEXT NOT NULL DEFAULT ''"),
        ("file_size",          "INTEGER NOT NULL DEFAULT 0"),
        ("file_type",          "TEXT NOT NULL DEFAULT ''"),
        ("parse_model_id",     "TEXT NOT NULL DEFAULT ''"),
    ]:
        col_name = col_def[0]
        col_type = col_def[1]
        if col_name not in oul_cols:
            _conn._exec(f"ALTER TABLE ontol_upload_log ADD COLUMN {col_name} {col_type}")

    # ── ontol_upload_log 索引 ── [FEAT] 上传日志表索引
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_oul_time ON ontol_upload_log(create_time)",
        "CREATE INDEX IF NOT EXISTS idx_oul_step ON ontol_upload_log(current_step)",
        "CREATE INDEX IF NOT EXISTS idx_oul_del ON ontol_upload_log(delete_flag)",
    ]:
        _conn._exec(idx_sql)

    _migrate_system_field_codes()
    _ensure_api_dynamic_source_fields()
    return _pool


# ═══════════════════════════════════════════════════════════════════════════
# 手动种子入口 — 调用 seed_default_data() 全量写入默认数据（INSERT OR IGNORE）
# ═══════════════════════════════════════════════════════════════════════════

def _migrate_system_field_codes() -> None:
    """Prefix existing preset codes once, without changing custom field codes."""
    for table, owner_col in (("ontol_model_attr", "ontol_model_id"),
                             ("ontol_domain_attr", "domain_model_id"),
                             ("ontol_feature_attr", "feature_model_id")):
        conflicts = _conn._run(
            f"SELECT a.{owner_col} AS owner_id, a.code FROM {table} a "
            f"JOIN {table} b ON b.{owner_col}=a.{owner_col} "
            "AND b.code='ontoL_' || a.code AND b.id!=a.id AND b.delete_flag='0' "
            "WHERE a.attr_is_system='1' AND a.delete_flag='0' "
            "AND substr(a.code, 1, 6) != 'ontoL_' LIMIT 1"
        )
        if conflicts:
            raise RuntimeError(f"系统字段前缀迁移存在编码冲突: {table}.{conflicts[0]['owner_id']}.{conflicts[0]['code']}")
        _conn._exec(
            f"UPDATE {table} SET code='ontoL_' || code "
            "WHERE attr_is_system='1' AND substr(code, 1, 6) != 'ontoL_'"
        )


def _ensure_api_dynamic_source_fields() -> None:
    """Add the API source contract to M_ROOT without changing existing field values."""
    fields = (
        ("M_ROOT_API_DYNAMIC_SOURCE", "动态接口函数", "ontoL_api_dynamic_source",
         "api_dynamic_source", 46,
         '{"api_source":{"api_code":"example_datasource","api_name":"example_db"},"props":{"name":"name"},"multi_instance":{"multi":"true","follow":"true"}}',
         "引用动态接口管理中的接口编码，运行时传入节点参数并调用接口"),
        ("M_ROOT_API_DYNAMIC_SOURCE_VAL", "动态接口返回值", "ontoL_api_dynamic_source_val",
         "0", 47, "", "接口调用的完整 JSON 响应，由推理运行时写入"),
    )
    for field_id, name, code, fmt, order, example, desc in fields:
        _conn._exec(
            "INSERT OR IGNORE INTO ontol_model_attr "
            "(id,ontol_model_id,name,code,attr_data_type,attr_length,attr_required,"
            "attr_default_value,attr_example_value,attr_is_system,attr_order,attr_desc,"
            "attr_format,attr_mapping,create_user,delete_flag) "
            "SELECT ?,'M_ROOT',?,?, '00','', '0','',?,'1',?,?,?,'00','system','0' "
            "WHERE EXISTS (SELECT 1 FROM ontol_model WHERE id='M_ROOT' AND delete_flag='0')",
            (field_id, name, code, example, order, desc, fmt),
        )
        _conn._exec(
            "INSERT INTO ontol_feature_attr "
            "(id,feature_model_id,name,code,attr_data_type,attr_length,"
            "attr_required,attr_default_value,attr_is_system,attr_order,attr_desc,"
            "attr_format,create_user,delete_flag) "
            "SELECT lower(hex(randomblob(16))), f.id,a.name,a.code,a.attr_data_type,"
            "a.attr_length,a.attr_required,'','1',a.attr_order,a.attr_desc,"
            "a.attr_format,'system','0' "
            "FROM ontol_feature_model f JOIN ontol_model_attr a ON a.id=? "
            "WHERE f.delete_flag='0' AND NOT EXISTS ("
            "SELECT 1 FROM ontol_feature_attr fa WHERE fa.feature_model_id=f.id "
            "AND fa.code=a.code AND fa.delete_flag='0')",
            (field_id,),
        )


def seed_default_data() -> None:
    """手动触发：写入全部默认种子数据（幂等，可重复执行）。"""
    if _conn is None:
        raise RuntimeError("SQLite not initialized. Call create_sqlite_db() first.")

    # 系统管理表写入 ontol_sys.db
    _sys_conn = _Conn(str(SYS_DB_PATH))

    now = _now()
    logger.info("种子数据写入中...")

    # ── ontol_model: 本体类型（M_*） + 边关系（R_*）──
    models = [
        ("M_ROOT",        "M_ROOT",             None,       "基本本体",     "M0", "0", "所有本体模型的根节点",                         "system", now, "1"),
        ("M_ENTITY",      "M_ENTITY",           "M_ROOT",   "实体",         "M1", "0", "可独立存在的物理或逻辑实体",                     "system", now, "1"),
        ("M_BEHAVIOR",    "M_BEHAVIOR",         "M_ROOT",   "行为",         "M2", "0", "实体可执行的动作或操作",                         "system", now, "1"),
        ("M_RULE",        "M_RULE",             "M_ROOT",   "规则",         "M3", "0", "约束、推理规则与业务逻辑",                       "system", now, "1"),
        ("M_SCENE",       "M_SCENE",            "M_ROOT",   "场景",         "M4", "0", "实体行为发生的时空上下文",                       "system", now, "1"),
        ("M_ACTOR",       "M_ACTOR",            "M_ROOT",   "行为主体",     "M5", "0", "具有自主决策能力的智能体/行为主体",               "system", now, "1"),
        ("M_EXCEPTION",   "M_EXCEPTION",        "M_ROOT",   "异常补偿",     "M6", "0", "异常处理与补偿回滚机制",                         "system", now, "1"),
        ("M_QUALITY",     "M_QUALITY",          "M_ROOT",   "质量约束",     "M7", "0", "数据质量校验约束与度量",                         "system", now, "1"),
        ("M_EVENT",       "M_EVENT",            "M_ROOT",   "事件",         "ME", "0", "本体中发生的状态变化事件",                       "system", now, "1"),
        ("M_TEMPLATE",    "M_TEMPLATE",         "M_ROOT",   "模板",         "MT", "0", "可复用的本体模板定义",                           "system", now, "1"),
        ("M_RULER",       "M_RULER",            "M_ROOT",   "规则主体",     "M8", "0", "规则主题：推理规则的组织与分类主体",              "system", now, "1"),
        ("R_ROOT",        "R_ROOT",             None,       "基本关系-边",  "R0", "0", "所有关系类型（边）的根节点",                     "system", now, "1"),
        ("R_CONTAINS",    "R_CONTAINS",         "R_ROOT",   "包含/归属",    "BS1","0", "搭骨架：表示层级与组成关系",                     "system", now, "1"),
        ("R_TRIGGERS",    "R_TRIGGERS",         "R_ROOT",   "触发/流转",    "BS2","0", "连流程：表示因果与先后顺序",                     "system", now, "1"),
        ("R_GOVERNS",     "R_GOVERNS",          "R_ROOT",   "约束/管辖",    "BS3","0", "挂标准：表示规则对行为的限制",                   "system", now, "1"),
        ("R_RAISES",      "R_RAISES",           "R_ROOT",   "引发/抛出",    "BS4","0", "标风险：表示正常行为导致异常的映射",             "system", now, "1"),
        ("R_INSTANTIATES","R_INSTANTIATES",     "R_ROOT",   "实例化/套用",  "BS5","0", "套模板：抽象模板与具体场景的映射",               "system", now, "1"),
        ("R_SUBCLASS_OF", "R_SUBCLASS_OF",      "R_ROOT",   "父子/继承",    "BS6","0", "父亲继承：子类指向父类，继承父类全部属性，子类可扩展新属性、可覆盖同名属性", "system", now, "1"),
        ("R_SUPERCLASS_OF","R_SUPERCLASS_OF",    "R_ROOT",   "超类/派生",    "BS7","0", "超类派生：父类指向子类，表示超类派生多个子类的方向，R_SUBCLASS_OF的逆关系", "system", now, "1"),
        ("R_CALLS",       "R_CALLS",            "R_ROOT",   "调用",         "TC1","0", "底层调用：代码或函数调用关系",                   "system", now, "1"),
        ("R_DEPENDS_ON",  "R_DEPENDS_ON",       "R_ROOT",   "依赖",         "TC2","0", "技术依赖：模块/文件/微服务之间的引用关系",       "system", now, "1"),
        ("R_GENERATES",   "R_GENERATES",        "R_ROOT",   "预期构建",     "AI1","0", "预期构建：业务场景与大模型预期的逻辑路径",       "system", now, "1"),
        ("R_PRODUCES",    "R_PRODUCES",         "R_ROOT",   "事实记录",     "AI2","0", "事实记录：业务场景与系统真实执行链路路径",       "system", now, "1"),
        ("R_VERIFIED_BY", "R_VERIFIED_BY",      "R_ROOT",   "验证/差距分析","AI3","0", "闭环验证：比对预期逻辑与执行事实的差异",         "system", now, "1"),
    ]
    for m in models:
        _conn._exec(
            "INSERT OR IGNORE INTO ontol_model(id,code,ontol_parent_id,name,ontol_data_type,ontol_model_status,ontol_model_desc,create_user,create_time,is_system) VALUES(?,?,?,?,?,?,?,?,?,?)",
            m,
        )

    # 兼容已有数据的 is_system 回写（INSERT OR IGNORE 不会更新已存在行）
    _conn._exec(
        "UPDATE ontol_model SET is_system='1' WHERE id IN ("
        + ",".join(f"'{m[0]}'" for m in models)
        + ")"
    )

    # ── ontol_model_attr: M_ROOT/R_ROOT 基底字段 ──
    a0 = None
    attrs = [
        # ── snowflake_id: 雪花算法全局唯一ID（排第一，替换旧 id）──
        ("M_ROOT_SNOWFLAKE_ID",   "M_ROOT","雪花ID","snowflake_id",          "INT",    "64", a0,"1",a0,a0,a0,"0","","1",1, "图唯一主键 — Snowflake 算法生成的 int64 全局唯一ID","system",now),
        ("R_ROOT_SNOWFLAKE_ID",   "R_ROOT","雪花ID","snowflake_id",          "INT",    "64", a0,"1",a0,a0,a0,"0","","1",1, "图唯一主键 — Snowflake 算法生成的 int64 全局唯一ID","system",now),
    # ── source_id: 原始基线为资产 UUID；副本仍以 int64 雪花 ID 追溯原始图元素 ──
    ("M_ROOT_SOURCE_ID",      "M_ROOT","溯源ID","source_id",              "VARCHAR","64", a0,"0",a0,a0,a0,"0","","1",2, "原始基线为本体资产 UUID；副本节点为原始节点 snowflake_id（INT）","system",now),
    ("R_ROOT_SOURCE_ID",      "R_ROOT","溯源ID","source_id",              "VARCHAR","64", a0,"0",a0,a0,a0,"0","","1",2, "原始基线为稳定资产关系键；副本边为原始边 snowflake_id（INT）","system",now),
        ("M_ROOT_VERIF_STATE", "M_ROOT",  "验证状态", "verification_state", "VARCHAR","4",a0,"0",a0,a0,a0,"0","0","1",32,"验证状态：0待验证/1已验证", "system",now),
        ("R_ROOT_VERIF_STATE", "R_ROOT",  "验证状态", "verification_state", "VARCHAR","4",a0,"0",a0,a0,a0,"0","0","1",18,"验证状态：0待验证/1已验证", "system",now),
        ("R_ROOT_CONFIDENCE",  "R_ROOT",  "置信度",   "confidence",         "DOUBLE", "4",a0,"0",a0,a0,a0,"0","0","1",19,"百分数，默认0",   "system",now),
        ("R_ROOT_WEIGHT_VALUE", "R_ROOT", "权重",     "weight_value",       "DOUBLE", "8","2","0",a0,a0,a0,"0","","1",17,"边的权重值，用于计算不同推理路径的权重比", "system",now),

        ("R_ROOT_CONDITION",      "R_ROOT","边条件约束",    "condition",          "VARCHAR","500",a0,"0",a0,a0,a0,"0","","1",1, "边的门控条件DSL:true通过 false跳过该边","system",now),
        ("M_ROOT_DESCRIPTION",     "M_ROOT","描述",        "description",        "TEXT","500", a0,"0",a0,a0,a0,"0","","1",13,"节点文字描述，导入/创建时填写","system",now),
        ("M_ROOT_PRECONDITION_VAL","M_ROOT","触发前约束返回值","precondition_val","TEXT","512",a0,"0",a0,a0,a0,"0","","1",33,"触发前执行的函数/表达式，推理机校验前置条件时计算","system",now),
        ("R_ROOT_CONDITION_VAL", "R_ROOT","边条件返回值",  "condition_val",      "TEXT","512",a0,"0",a0,a0,a0,"0","","1",20,"边的条件DSL执行结果值，推理机计算后回写","system",now),
        ("M_ROOT_FUNC_VAL",       "M_ROOT","执行效果返回值",  "execution_val",         "TEXT","512",a0,"0",a0,a0,a0,"0","","1",34,"执行函数的结果值存储位置，推理机计算后回写","system",now),
        ("R_ROOT_FUNC_VAL",       "R_ROOT","执行效果返回值",  "execution_val",         "TEXT","512",a0,"0",a0,a0,a0,"0","","1",21,"执行函数的结果值存储位置，推理机计算后回写","system",now),
        ("R_ROOT_FUNC",           "R_ROOT","执行效果函数","execution",                "VARCHAR","500",a0,"0",a0,a0,a0,"0","","1",22,"节点/边自身行为DSL，不影响路由判断和阻断传播（阻断只涉及precondition），执行成功或失败不级联下游","system",now),
        ("R_ROOT_FUNC_TIMEOUT_MS","R_ROOT","函数超时毫秒","execution_timeout_ms",     "INT",    "10", a0,"0",a0,a0,a0,"0","5000","1",23,"动态函数执行超时(毫秒)，默认5000","system",now),
        ("M_ROOT_LLM_MESSAGE",    "M_ROOT","大模型解释说明","llm_message",      "TEXT","1000",a0,"0",a0,a0,a0,"0","","1",35,"大模型推理时自动写入的说明描述","system",now),
        ("R_ROOT_LLM_MESSAGE",    "R_ROOT","大模型解释说明","llm_message",      "TEXT","1000",a0,"0",a0,a0,a0,"0","","1",24,"大模型推理时自动写入的说明描述","system",now),
        ("M_ROOT_PRECONDITION_MSG","M_ROOT","触发前约束返回信息","precondition_msg","TEXT","1000",a0,"0",a0,a0,a0,"0","","1",36,"precondition符号语言执行后的返回信息","system",now),
        ("R_ROOT_CONDITION_MSG",  "R_ROOT","边条件返回信息","condition_msg",       "TEXT","1000",a0,"0",a0,a0,a0,"0","","1",25,"边的条件DSL执行后的返回信息","system",now),
        ("M_ROOT_FUNC_MSG",        "M_ROOT","执行效果返回信息","execution_msg",          "TEXT","1000",a0,"0",a0,a0,a0,"0","","1",37,"execution 执行后的返回信息","system",now),
        ("R_ROOT_FUNC_MSG",        "R_ROOT","执行效果返回信息","execution_msg",          "TEXT","1000",a0,"0",a0,a0,a0,"0","","1",26,"execution 执行后的返回信息","system",now),
        ("M_ROOT_RULE_IMPACT",     "M_ROOT","推理影响",    "impacted_by",        "TEXT","500", a0,"0",a0,a0,a0,"0","","1",38,"推理规则对节点产生的影响描述","system",now),
        ("M_ROOT_DS_NODE_CNT",     "M_ROOT","影响下游节点数","ds_node_cnt",       "INT",  "10", a0,"0",a0,a0,a0,"0","0","1",39,"本节点被阻断时同时级联阻断下游N个节点，0=不级联","system",now),
        ("M_ROOT_ORDER",           "M_ROOT","排序",        "order",              "INT",  "10", a0,"0",a0,a0,a0,"0","0","1",40,"排序序号","system",now),
        ("R_ROOT_RULE_IMPACT",     "R_ROOT","推理影响",    "impacted_by",        "TEXT","500", a0,"0",a0,a0,a0,"0","","1",28,"推理规则对边产生的影响描述","system",now),
        ("R_ROOT_ORDER",           "R_ROOT","排序",        "order",              "INT",  "10", a0,"0",a0,a0,a0,"0","0","1",29,"排序序号","system",now),
        ("R_ROOT_DESCRIPTION",    "R_ROOT","节点描述",    "description",        "TEXT","500", a0,"0",a0,a0,a0,"0","","1",27,"边的文字描述，导入/创建时填写","system",now),
        # ── relationship: 推理机克隆时沿该边类型爬祖先继承属性 ──
        ("M_ROOT_RELATIONSHIP",   "M_ROOT","关系关联语法","relationship",       "VARCHAR","200",a0,"0",a0,a0,a0,"0","","1",41,"推理机克隆时沿该边类型爬祖先继承属性，如 owl2:subClassOf","system",now),
        ("R_ROOT_RELATIONSHIP",   "R_ROOT","关系关联语法","relationship",       "VARCHAR","200",a0,"0",a0,a0,a0,"0","","1",30,"推理机克隆时沿该边类型爬祖先继承属性，如 owl2:subClassOf","system",now),
        # ── validationType: 规则校验级别，节点和边通用 ──
        ("M_ROOT_VALIDATION_TYPE","M_ROOT","校验类型","validationType",        "VARCHAR","10", a0,"0",a0,a0,a0,"0","Strong","1",42,"规则校验级别：Strong强校验阻断/Weak弱校验提醒不阻断","system",now),
        ("R_ROOT_VALIDATION_TYPE","R_ROOT","校验类型","validationType",        "VARCHAR","10", a0,"0",a0,a0,a0,"0","Strong","1",31,"规则校验级别：Strong强校验阻断/Weak弱校验提醒不阻断","system",now),
        # ── ont_type: 本体类型 ──
        ("M_ROOT_ONT_TYPE",        "M_ROOT","本体类型","ont_type",             "VARCHAR","50", a0,"0",a0,a0,a0,"0","","1",5, "本体类型标识：M_ENTITY/M_BEHAVIOR/M_EXCEPTION 等","system",now),
        # ── db_dynamic_source: 动态数据来源标识 ──
        ("M_ROOT_DB_SOURCE",       "M_ROOT","动态数据来源","db_dynamic_source",  "VARCHAR","100",a0,"0",a0,a0,a0,"0",'{"db_source": {"db_code": "example_datasource", "db_name": "example_db", "query": "SELECT * FROM entity WHERE id = :id"}, "props": {"name": "name"}, "multi_instance": {"multi": "true", "follow": "true"}}',"1",43,"节点数据来源的数据库标识，标注数据存储于哪个库/表","system",now),
        # ── db_dynamic_source_val: 动态数据来源查询返回值 ──
        ("M_ROOT_DB_SOURCE_VAL",   "M_ROOT","动态数据来源返回值","db_dynamic_source_val","TEXT","1000",a0,"0",a0,a0,a0,"0","","1",44,"db_dynamic_source 动态数据来源查询返回值的存储字段，克隆时执行查询后写入","system",now),
        # ── template_id: 模板ID，保存关联的业务领域模板或特征本体模板ID ──
        ("M_ROOT_TEMPLATE_ID",     "M_ROOT","模板ID",      "template_id",        "VARCHAR","50", a0,"0",a0,a0,a0,"0","","1",45,"关联的业务领域模板或特征本体模板ID（ontol_domain_model / ontol_feature_model 的 id）","system",now),
    ]
    for a in attrs:
        system_attr = (*a[:3], a[3] if a[3].startswith("ontoL_") else f"ontoL_{a[3]}", *a[4:])
        _conn._exec(
            "INSERT OR IGNORE INTO ontol_model_attr(id,ontol_model_id,name,code,attr_data_type,attr_length,attr_digit,attr_is_only,attr_cascade_colum,attr_data_source_flag,attr_data_source,attr_required,attr_default_value,attr_is_system,attr_order,attr_desc,create_user,create_time) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            system_attr,
        )

    # INSERT OR IGNORE 不会更新已有系统字段，故每次初始化均显式固化其编辑器声明。
    _conn._exec(
        "UPDATE ontol_model_attr SET attr_format='dynamic_source' "
        "WHERE id='M_ROOT_DB_SOURCE' AND ontol_model_id='M_ROOT' AND attr_is_system='1'"
    )

    # ── 迁移：本体字段默认值 → 示例值（原 attr_default_value 内容实为示例，清空默认值）──
    _conn._exec(
        "UPDATE ontol_model_attr SET attr_example_value = attr_default_value, attr_default_value = '' "
        "WHERE attr_default_value IS NOT NULL AND attr_default_value != ''"
    )

    # ── 领域模型预设字段：从本体模板继承字段补全（attr_is_system='1'）──
    # 遍历所有领域模型，把其关联本体模板（ontol_model_id）的继承字段补入 ontol_domain_attr
    from business.domain_model.domain_service import sync_preset_fields_from_ontology
    _domain_rows = _conn._run(
        "SELECT id, ontol_model_id FROM ontol_domain_model "
        "WHERE delete_flag='0' AND ontol_model_id IS NOT NULL AND ontol_model_id != ''"
    )
    for _dr in _domain_rows:
        sync_preset_fields_from_ontology(_dr["id"], _dr["ontol_model_id"])

    # ── RBAC 角色 (6 条) ──
    for r in [
        ("1","SUPER_ADMIN","超级管理员",        "拥有系统所有权限",              "1",now),
        ("2","ADMIN",      "系统管理员",        "负责系统日常维护和配置",        "1",now),
        ("3","MANAGER",    "组织管理员(部门领导)","管理本部门人员及业务审批",     "1",now),
        ("4","EMPLOYEE",   "普通员工",          "执行日常业务操作",              "1",now),
        ("5","AUDITOR",    "审计员",            "查看系统日志和操作记录",        "1",now),
        ("6","GUEST",      "访客",              "仅拥有只读权限",                "0",now),
    ]:
        _sys_conn._exec(
            "INSERT OR IGNORE INTO ontol_sys_role(id,code,name,description,status,create_time,is_system) VALUES(?,?,?,?,?,?,'1')", r)

    # ── RBAC 权限 (8 条) ──
    for p in [
        ("1","user:add","新增用户","action","用户管理","允许创建新用户账号"),
        ("2","user:edit","编辑用户","action","用户管理","允许修改用户基本信息"),
        ("3","user:delete","删除用户","action","用户管理","允许删除用户账号"),
        ("4","role:view","查看角色","menu","角色管理","允许查看角色列表"),
        ("5","role:assign","分配角色","action","角色管理","允许为用户分配角色"),
        ("6","org:view","查看组织","menu","组织管理","允许查看组织架构树"),
        ("7","log:view","查看日志","menu","系统监控","允许查看操作日志"),
        ("8","data:export","数据导出","action","报表中心","允许导出业务数据"),
    ]:
        _sys_conn._exec(
            "INSERT OR IGNORE INTO ontol_sys_permission(id,code,name,perm_type,module,description,create_time,is_system) VALUES(?,?,?,?,?,?,?,'1')", (*p, now))

    # ── RBAC 角色组 (5 条) ──
    for g in [
        ("1","管理层组","management","[1, 2, 3]","包含所有具有管理权限的角色","1",now),
        ("2","执行层组","execution","[4]","普通业务执行人员","1",now),
        ("3","运维安全组","ops_security","[1, 2, 5]","负责系统稳定与安全审计","1",now),
        ("4","临时项目组","temp_project","[3, 4]","特定项目期间的临时权限组合","1",now),
        ("5","外部合作组","external","[6]","供外部合作伙伴使用的受限角色","1",now),
    ]:
        _sys_conn._exec(
            "INSERT OR IGNORE INTO ontol_sys_role_group(id,name,code,role_ids,description,status,create_time,is_system) VALUES(?,?,?,?,?,?,?,'1')", g)

    # ── 菜单：系统管理子菜单 ──
    sys_menus = [
        ("14","系统管理","/sys","0",99,"setting","menu"),
        ("15","用户管理","/sys/users","14",1,"user","menu"),
        ("16","角色管理","/sys/roles","14",2,"team","menu"),
        ("17","部门管理","/sys/depts","14",3,"apartment","menu"),
        ("19","权限管理","/sys/permissions","14",5,"shield","menu"),
        ("20","菜单管理","/sys/menus","14",6,"menu","menu"),
        ("21","角色组管理","/sys/role-groups","14",7,"group","menu"),
        ("22","操作日志","/sys/oper-logs","14",8,"file-text","menu"),
        ("23","登录日志","/sys/login-logs","14",9,"log-in","menu"),
        ("48","运行日志中心","/runtime-logs","14",9.5,"activity","menu"),
        ("28","DSL测试","/dsl-test","14",10,"code","menu"),
        ("29","API测试","/test-api","14",11,"terminal","menu"),
        ("34","项目管理","/project-manage","14",12,"folder","menu"),
    ]
    for m in sys_menus:
        _sys_conn._exec(
            "INSERT OR IGNORE INTO ontol_sys_menu(id,name,path,parent_id,sort_order,icon,menu_type,create_time,is_system) VALUES(?,?,?,?,?,?,?,?,'1')", (*m, now))

    # ── 菜单：导航栏 (14 个根菜单) ──
    for m in [
        ("1","首页","/","0",1,"home","menu"),
        ("43","驾驶舱","/ontology-cockpit","0",1.5,"dashboard","menu"),
        ("2","AI 对话","/api_chat","0",2,"message","menu"),
        ("3","场景管理","javascript:void(0)","0",3,"layout","menu"),
        ("46","场景配置","/prompt-manager","3",1,"settings","menu"),
        ("47","定制化页面","/scene-chat-custom","3",2,"message-circle","menu"),
        ("4","词典","/dictionary","10",1,"database","menu"),
        ("26","本体管理","javascript:void(0)","0",5,"book-open","menu"),
        ("5","本体规范","/ontology-template","26",1,"file-text","menu"),
        ("6","本体资产","/domain-model","26",2,"briefcase","menu"),
        ("45","本体治理","/governance","26",3,"shield-check","menu"),
        ("31","语义词典","/semantic-translation","26",4,"globe","menu"),
        ("7","本体建模","javascript:void(0)","0",6,"share","menu"),
        ("32","世界建模","/ontology","7",1,"share","menu"),
        ("25","视图模式","/view-model","7",3,"eye","menu"),
        ("44","数字孪生","/digital-twin","0",7,"monitor","menu"),
        ("8","沙盘推演","javascript:void(0)","0",8,"target","menu"),
        ("41","沙盘推演","/sandbox-wargame","8",1,"target","menu"),
        ("42","态势推演","/sandbox-wargame-situation","8",2,"eye","menu"),
        ("9","文件上传","/upload","0",9,"upload","menu"),
        ("10","数据管理","javascript:void(0)","0",10,"server","menu"),
        ("40","编码设置","/code-config","10",0,"hash","menu"),
        ("49","MCP 管理","/mcp-manage","10",1,"plug","menu"),
        ("30","数据源管理","/datamanage","10",2,"server","menu"),
        ("11","动态接口","/dynamic-api-manager","0",11,"code","menu"),
        ("12","模型管理","/llm-config","14",7.5,"cpu","menu"),
        ("13","审核记录","/audit-log","0",13,"check-circle","menu"),
        ("24","数据管道","/data-pipeline","10",3,"list","menu"),
    ]:
        _sys_conn._exec(
            "INSERT OR IGNORE INTO ontol_sys_menu(id,name,path,parent_id,sort_order,icon,menu_type,create_time,is_system) VALUES(?,?,?,?,?,?,?,?,'1')", (*m, now))

    # ── 组织/部门 (7 条) ──
    for d in [
        ("1","总公司","0",1,"张三",1,"1",now),
        ("2","研发中心","1",2,"李四",1,"1",now),
        ("3","市场部","1",2,"王五",2,"1",now),
        ("4","人力资源部","1",2,"赵六",3,"1",now),
        ("5","前端开发组","2",3,"孙七",1,"1",now),
        ("6","后端开发组","2",3,"周八",2,"1",now),
        ("7","华东销售区","3",3,"吴九",1,"1",now),
    ]:
        _sys_conn._exec(
            "INSERT OR IGNORE INTO ontol_sys_dept(id,name,parent_id,dept_level,leader,sort_order,status,create_time,is_system) VALUES(?,?,?,?,?,?,?,?,'1')", d)

    # ── 数据源类型（id=固定 uuid 主键，code=业务编码）──
    _conn._exec(
        "INSERT OR IGNORE INTO ontol_datasource_type(id,name,code,datasource_description,is_system,create_time) VALUES(?,?,?,?,'1',?)",
        ("a1b2c3d4e5f60718293a4b5c6d7e8f01","mysql","DB_MYSQL","MySQL 关系型数据库",now))
    _conn._exec(
        "INSERT OR IGNORE INTO ontol_datasource_type(id,name,code,datasource_description,is_system,create_time) VALUES(?,?,?,?,'1',?)",
        ("a1b2c3d4e5f60718293a4b5c6d7e8f02","memgraph","DS_MEMGRAPH","Memgraph 图数据库",now))
    _conn._exec(
        "INSERT OR IGNORE INTO ontol_datasource_type(id,name,code,datasource_description,is_system,create_time) VALUES(?,?,?,?,'1',?)",
        ("a1b2c3d4e5f60718293a4b5c6d7e8f03","SQLite","DS_SQLITE","SQLite 嵌入式数据库",now))
    _conn._exec(
        "INSERT OR IGNORE INTO ontol_datasource_type(id,name,code,datasource_description,is_system,create_time) VALUES(?,?,?,?,'1',?)",
        ("a1b2c3d4e5f60718293a4b5c6d7e8f04","Oracle","DB_ORACLE","Oracle 关系型数据库",now))

    # ── 数据源（种子：默认项目的基础数据库配置） ──
    _conn._exec(
        "INSERT OR IGNORE INTO ontol_datasource(id,name,ontol_datasource_type_id,username,url_path,password,config_extra,status,create_time,is_system) "
        "VALUES(2,'默认项目-图数据库连接','a1b2c3d4e5f60718293a4b5c6d7e8f02','neo4j','bolt://127.0.0.1:7687','12345678','{}',1,?,'1')", (now,))
    _conn._exec(
        "INSERT OR IGNORE INTO ontol_datasource(id,name,ontol_datasource_type_id,username,url_path,password,config_extra,status,create_time,is_system) "
        "VALUES(3,'默认项目-业务数据库连接','a1b2c3d4e5f60718293a4b5c6d7e8f03','','infrastructure/db/ontol.db','','{}',1,?,'1')", (now,))

    # ── 任务节点类型 12 种 ── [FEAT] 画布左侧面板节点类型元数据
    _NODE_TYPES = [
        # id, code, name, flow_type, group_label, label, desc, color, border_radius, input_schema, output_schema, sort_order
        ("NT01","start",    "开始",       "00","流程控制","开始节点",   "流程起点，触发整个编排链路",                             "#22c55e","20px",'{"trigger_input": {"type":"object","desc":"触发入参"}}',                                               '{"trigger_output": {"type":"object","desc":"触发产出"}}',                                            1,now),
        ("NT02","end",      "结束",       "01","流程控制","结束节点",   "流程终点，标记编排完成",                                 "#ef4444","20px",'{}',                                                                                                                          '{"result": {"type":"object","desc":"最终结果"}}',                                                    2,now),
        ("NT03","source",   "数据源",     "02","数据转换","数据源",     "从外部 API/DB/文件读取数据并输出为 JSON",                "#4ade80","20px",'{"config": {"type":"object","desc":"数据源配置"}}',                                                         '{"data": {"type":"array","desc":"原始数据"}}',                                                       3,now),
        ("NT04","filter",   "过滤",       "02","数据转换","过滤",       "按条件筛选上游 JSON 数据",                                "#60a5fa","6px", '{"data": {"type":"array","desc":"输入数据"},"condition":{"type":"string","desc":"DSL 条件"}}',            '{"filtered_data": {"type":"array","desc":"过滤后数据"}}',                                             4,now),
        ("NT05","transform","转换/映射",  "02","数据转换","转换/映射", "对上游 JSON 逐字段转换映射",                             "#fbbf24","6px", '{"data": {"type":"array","desc":"输入数据"},"mapping":{"type":"object","desc":"字段映射表"}}',           '{"transformed_data": {"type":"array","desc":"转换后数据"}}',                                          5,now),
        ("NT06","join",     "合并/Join",  "02","数据转换","合并/Join", "从多个上游分支合并 JSON 数据",                           "#2dd4bf","6px", '{"left": {"type":"array","desc":"左分支数据"},"right": {"type":"array","desc":"右分支数据"},"on":{"type":"string","desc":"JOIN条件"}}',  '{"merged_data": {"type":"array","desc":"合并后数据"}}',                                              6,now),
        ("NT07","aggregate","聚合",       "02","数据转换","聚合",       "对上一步 JSON 做 sum/avg/count 等聚合计算",             "#c084fc","6px", '{"data": {"type":"array","desc":"输入数据"},"groupBy":{"type":"string","desc":"分组字段"},"metric":{"type":"string","desc":"聚合函数"}}','{"aggregated": {"type":"array","desc":"聚合结果"}}',                                              7,now),
        ("NT08","sink",     "输出",       "02","数据转换","输出",       "将 JSON 数据落地到目标存储/导出文件",                    "#f87171","20px",'{"data": {"type":"array","desc":"待输出数据"}}',                                                         '{"export_result": {"type":"object","desc":"输出结果：条数/文件路径"}}',                            8,now),
        ("NT09","agent",    "LLM 智能体",  "04","智能体","LLM 智能体", "调用 LLM 模型完成推理/总结/分类等 AI 任务",               "#60a5fa","6px", '{"llm_model": {"type":"string","desc":"模型ID"},"system_prompt":{"type":"string","desc":"系统提示词"},"user_input":{"type":"string","desc":"输入文本"}}',  '{"response": {"type":"string","desc":"LLM 返回文本"}}',                                             9,now),
        ("NT10","tool",     "工具调用",   "04","智能体","工具调用",     "调用外部 API/工具函数并返回 JSON 结果",                  "#fbbf24","6px", '{"tool_name": {"type":"string","desc":"工具名"},"tool_args": {"type":"object","desc":"工具入参"}}',         '{"tool_response": {"type":"object","desc":"工具返回"}}',                                            10,now),
        ("NT11","router",   "条件路由",   "04","智能体","条件路由",     "按条件分流到不同下游分支",                               "#c084fc","6px", '{"condition": {"type":"string","desc":"DSL条件"},"data": {"type":"object","desc":"待路由数据"}}',        '{"route_to": {"type":"string","desc":"路由目标分支"},"data": {"type":"object","desc":"路由数据"}}', 11,now),
        ("NT12","approve",  "人工审批",   "04","智能体","人工审批",     "暂停自动化，等待人工审批后继续流转",                      "#f472b6","6px", '{"approve_type": {"type":"string","desc":"审批类型"},"context": {"type":"object","desc":"审批上下文"}}',  '{"approved": {"type":"boolean","desc":"是否通过"},"comment": {"type":"string","desc":"审批意见"}}',  12,now),
    ]
    for nt in _NODE_TYPES:
        _conn._exec(
            "INSERT OR IGNORE INTO ontol_task_node_type(id,code,name,flow_type,group_label,node_type_label,node_type_desc,color,border_radius,input_schema,output_schema,sort_order,create_time,is_system) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'1')",
            nt,
        )

    # ── 管理用户 admin/admin123 ──
    from business.security.auth_service import hash_password as _hash
    _sys_conn._exec(
        "INSERT OR IGNORE INTO ontol_sys_user(id,name,code,password,email,phone,status,create_time,is_system,theme,lang,current_project) VALUES('U001','admin','admin',?,?,?,?,?,'1','01','zh_CN','')",
        (_hash("admin123"), "admin@ontol.local", "", "1", now))

    # ── admin → SUPER_ADMIN 绑定 ──
    _sys_conn._exec(
        "INSERT OR IGNORE INTO ontol_sys_user_role(id,name,code,user_id,role_id,create_time,is_system) VALUES('UR001','admin-super-admin','','U001','1',?,'1')",
        (now,))

    _ensure_api_dynamic_source_fields()
    logger.info("种子数据写入完成")


def get_sqlite_pool() -> _Pool:
    global _pool
    if _pool is None:
        raise RuntimeError("SQLite not initialized. Call create_sqlite_db() first.")
    return _pool


def get_sqlite_conn() -> _Conn:
    global _conn
    if _conn is None:
        raise RuntimeError("SQLite not initialized.")
    return _conn
