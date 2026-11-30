"""
数据源查询执行器 — 通用驱动
============================
推理机复制节点（clone_node）时，根据节点 `db_dynamic_source` 里的 `db_code` 找到
`/datamanage` 页配置的数据源，按数据源类型路由到对应驱动执行查询，返回结果行。

职责边界（强制）：
- 本模块负责「数据源的通用驱动 + 数据库配置执行」，是全系统唯一的数据源查询入口。
- 推理机 clone_node 只调用 execute_datasource_query，不感知具体数据库类型/驱动。

数据源类型（ontol_datasource_type.name）：mysql / memgraph / sqlite

同步驱动（sqlite3 / pymysql）经 asyncio.to_thread 丢到线程池，避免阻塞推理机事件循环；
异步驱动（neo4j/Memgraph）直接 await。
"""
import asyncio
import datetime
import json
import re
import sqlite3
import time

# oracledb 需顶层导入：python-oracledb 存在循环导入（connection.py 反向 import oracledb），
# 若放函数内懒加载，多线程（asyncio.to_thread）并发首次 import 时会拿到半初始化模块，
# 报 "partially initialized module 'oracledb' has no attribute 'errors'"。
import oracledb
from sqlalchemy import text
from sqlalchemy.dialects import mysql

from infrastructure.db import datamanage_repo


async def execute_datasource_query(datasource_code: str, query: str, params: dict = None, db_name: str = None) -> list:
    """
    根据数据源 code 执行 SQL 语句（读+写），返回结果。

    读操作（SELECT）返回结果行列表 list[dict]（每行键=列名/别名）；写操作（INSERT/UPDATE/DELETE）提交后返回 [{"affected": 受影响行数}]。

    :param datasource_code: 数据源业务编码（ontol_datasource.code），对应 db_dynamic_source.db_code
    :param query: SQL 语句，可含命名参数占位符（如 :customer_id）
    :param params: 参数值 dict（{参数名: 值}），透传给底层驱动
    :param db_name: 目标数据库名（db_dynamic_source.db_name），MySQL/Memgraph 用于选库，SQLite 忽略
    :return: 读→结果行列表；写→[{"affected": N}]
    :raises ValueError: 数据源不存在或类型不支持
    """
    # 查数据源配置（按 code）
    ds = datamanage_repo.get_datasource_by_code(datasource_code)
    if ds is None:
        raise ValueError(f"数据源 code 不存在: {datasource_code}")

    # 查数据源类型 → 路由驱动
    type_row = datamanage_repo.get_datasource_type(ds.get("ontol_datasource_type_id") or "")
    type_name = (type_row.get("name") or "").strip().lower() if type_row else ""

    if type_name == "sqlite":
        return await asyncio.to_thread(_exec_sqlite, ds, query, params)
    if type_name == "mysql":
        return await asyncio.to_thread(_exec_mysql, ds, query, params, db_name)
    if type_name == "memgraph":
        return await _exec_memgraph(ds, query, params, db_name)
    if type_name == "oracle":
        return await asyncio.to_thread(_exec_oracle, ds, query, params)
    raise ValueError(f"不支持的数据源类型: {type_name or ds.get('ontol_datasource_type_id')}")


_SQL_IDENTIFIER = re.compile(r"[^\W\d]\w*\Z", re.UNICODE)


def _quote_sql_identifier(identifier: str, type_name: str) -> str:
    quote = "`" if type_name == "mysql" else '"'
    parts = identifier.split(".")
    if not all(_SQL_IDENTIFIER.fullmatch(part) for part in parts):
        raise ValueError(f"非法 SQL 标识符: {identifier}")
    # Oracle 未加引号创建的 ASCII 表名和列名在字典中为大写。
    return ".".join(f"{quote}{part.upper() if type_name == 'oracle' and part.isascii() else part}{quote}"
                    for part in parts)


async def execute_datasource_sim_query(datasource_code: str, db_sim: dict, db_name: str = None) -> list:
    """Query a SQL table using the node's db_sim JSON as equality conditions."""
    if not isinstance(db_sim, dict):
        raise ValueError("缺少 db_sim JSON 对象，无法生成数据源查询")
    table = db_sim.get("table")
    keys = {key: value for key, value in db_sim.items() if key != "table"}
    if not isinstance(table, str) or not table or not all(_SQL_IDENTIFIER.fullmatch(part) for part in table.split(".")):
        raise ValueError("db_sim.table 必须是合法的表名")
    if not keys or any(not isinstance(key, str) or not _SQL_IDENTIFIER.fullmatch(key) for key in keys):
        raise ValueError("db_sim 至少需要一个合法的查询字段")

    ds = datamanage_repo.get_datasource_by_code(datasource_code)
    if ds is None:
        raise ValueError(f"数据源 code 不存在: {datasource_code}")
    type_row = datamanage_repo.get_datasource_type(ds.get("ontol_datasource_type_id") or "")
    type_name = (type_row.get("name") or "").strip().lower() if type_row else ""
    if type_name not in {"sqlite", "mysql", "oracle"}:
        raise ValueError(f"db_sim 表查询不支持数据源类型: {type_name}")

    predicates = []
    params = {}
    for index, (key, value) in enumerate(keys.items()):
        column = _quote_sql_identifier(key, type_name)
        if value is None:
            predicates.append(f"{column} IS NULL")
        else:
            bind_name = f"p{index}"
            placeholder = f"%({bind_name})s" if type_name == "mysql" else f":{bind_name}"
            predicates.append(f"{column} = {placeholder}")
            params[bind_name] = value
    query = f"SELECT * FROM {_quote_sql_identifier(table, type_name)} WHERE " + " AND ".join(predicates)
    return await execute_datasource_query(datasource_code, query, params, db_name)


# ═══════════════════════════════════════════════════════════════
# 各类型驱动
# ═══════════════════════════════════════════════════════════════

def _exec_sqlite(ds: dict, query: str, params: dict) -> list:
    """SQLite 驱动（同步）：url_path 或 config_extra.database 为 db 文件路径。支持读（返回行）和写（提交后返回受影响行数）。"""
    cfg = _safe_json(ds.get("config_extra"))
    db_path = cfg.get("database") or ds.get("url_path") or ""
    if not db_path:
        raise ValueError("SQLite 数据源缺少 url_path/database 配置")
    conn = sqlite3.connect(db_path)
    try:
        conn.row_factory = sqlite3.Row
        cur = conn.execute(query, params or {})
        if cur.description is not None:
            # 读操作：返回结果行
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
        # 写操作：提交事务，返回受影响行数
        conn.commit()
        return [{"affected": cur.rowcount}]
    finally:
        conn.close()


def _exec_mysql(ds: dict, query: str, params: dict, db_name: str = None) -> list:
    """MySQL 驱动（同步，依赖 pymysql）。db_name 优先选库。支持读（返回行）和写（提交后返回受影响行数）。"""
    try:
        import pymysql
    except ImportError as e:
        raise ValueError("MySQL 数据源需安装 pymysql 驱动") from e
    cfg = _safe_json(ds.get("config_extra"))
    conn = pymysql.connect(
        host=cfg.get("host", "127.0.0.1"),
        port=int(cfg.get("port", 3306)),
        user=ds.get("username", ""),
        password=ds.get("password", ""),
        database=db_name or cfg.get("database", ""),
        charset="utf8mb4",
    )
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            if params and any(f":{name}" in query for name in params):
                query = str(text(query).compile(dialect=mysql.dialect(paramstyle="pyformat")))
            cur.execute(query, params or {})
            if cur.description is not None:
                # 读操作：返回结果行
                return list(cur.fetchall())
            # 写操作：提交事务，返回受影响行数
            conn.commit()
            return [{"affected": cur.rowcount}]
    finally:
        conn.close()


async def _exec_memgraph(ds: dict, query: str, params: dict, db_name: str = None) -> list:
    """Memgraph 驱动（异步）：复用系统图数据库 bolt 驱动执行 Cypher，db_name 选库。"""
    from infrastructure.graph.neo4j import get_driver as _get_graph_driver
    driver = await _get_graph_driver()
    session_kw = {"database": db_name} if db_name else {}
    async with driver.session(**session_kw) as session:
        result = await session.run(query, params or {})
        return await result.data()


def _exec_oracle(ds: dict, query: str, params: dict) -> list:
    """Oracle 驱动（同步，thin 模式）：从数据源配置解析连接参数执行 SQL。

    连接参数从数据源字段解析：url_path=host:port、username/password=账号、
    config_extra.service_name=服务名（sid 次之）。读返回行，写提交返回受影响行数。
    """
    cfg = _safe_json(ds.get("config_extra"))
    url = ds.get("url_path", "")
    username = ds.get("username", "")
    password = ds.get("password", "")
    # service_name/sid 从 config_extra 解析（标准 JSON，如 {"service_name":"xxx"}）
    service_name = str(cfg.get("service_name") or "")
    sid = str(cfg.get("sid") or "")
    return _exec_oracle_raw(url, username, password, service_name, sid, query, params or {})


# ═══════════════════════════════════════════════════════════════
# Oracle 通用 SQL 执行（对外方法）
# ═══════════════════════════════════════════════════════════════

def _parse_oracle_url(url: str) -> tuple[str, int]:
    """解析 Oracle url → (host, port)。格式 host 或 host:port，默认端口 1521。"""
    url = (url or "").strip()
    if not url:
        raise ValueError("Oracle url 不能为空")
    if ":" in url:
        host, port = url.rsplit(":", 1)
        return host, int(port)
    return url, 1521


# Oracle 连接重试参数 — 应对瞬态网络错误（DPY-6005 / WinError 10054 远程主机强迫关闭连接）
_ORACLE_RETRY_TIMES = 3      # 最多尝试连接次数
_ORACLE_RETRY_DELAY = 0.5    # 每次重试间隔秒数


def _connect_oracle_with_retry(username: str, password: str, dsn: str):
    """带重试的 Oracle 连接 — 瞬态断连（10054）失败后重试 N 次，全部失败才抛异常。

    远程克隆库网络不稳定，单次 connect 失败不代表数据库不可用，重试可显著降低误阻断。
    """
    last_err = None
    for i in range(_ORACLE_RETRY_TIMES):
        try:
            return oracledb.connect(user=username, password=password, dsn=dsn)
        except Exception as e:
            last_err = e
            if i < _ORACLE_RETRY_TIMES - 1:
                time.sleep(_ORACLE_RETRY_DELAY)
    raise last_err


def _exec_oracle_raw(url: str, username: str, password: str, service_name: str, sid: str, sql: str, params: dict) -> list:
    """[sync] 执行 Oracle SQL（thin 模式，无需 Instant Client）。读返回行，写提交返回受影响行数。"""
    host, port = _parse_oracle_url(url)
    # DSN：sid 优先，其次 service_name，皆无则默认 host:port
    if sid:
        dsn = oracledb.makedsn(host, port, sid=sid)
    elif service_name:
        dsn = oracledb.makedsn(host, port, service_name=service_name)
    else:
        dsn = oracledb.makedsn(host, port)
    conn = _connect_oracle_with_retry(username, password, dsn)
    try:
        cur = conn.cursor()
        cur.execute(sql, params or {})
        if cur.description is not None:
            # 读操作：返回结果行
            cols = [d[0] for d in cur.description]
            rows: list[dict] = []
            for row in cur.fetchall():
                d = {}
                for c, v in zip(cols, row):
                    # LOB 字段在连接关闭后不可读（DPY-1001），必须在 close 前 read 成字符串
                    if v is not None and isinstance(v, oracledb.LOB):
                        try:
                            v = v.read()
                        except Exception:
                            v = None
                        # BLOB 返回 bytes → 尝试 UTF-8 解码，失败则替换错误字符兜底
                        if isinstance(v, bytes):
                            v = v.decode("utf-8", errors="replace")
                    # DATE/DATETIME 字段转字符串 — 避免 datetime 对象写入 Memgraph 时 neo4j 驱动序列化失败
                    elif v is not None and isinstance(v, datetime.datetime):
                        v = v.strftime("%Y-%m-%d %H:%M:%S")
                    elif v is not None and isinstance(v, datetime.date):
                        v = v.isoformat()
                    d[c] = v
                rows.append(d)
            return rows
        # 写操作：提交事务，返回受影响行数
        conn.commit()
        return [{"affected": cur.rowcount}]
    finally:
        conn.close()


async def execute_oracle_sql(url: str, username: str, password: str,
                             service_name: str = "", sid: str = "",
                             sql: str = "", params: dict = None) -> list:
    """Oracle 通用 SQL 执行（对外方法，thin 模式纯 Python 协议，无需 Oracle Instant Client）。

    参数:
        url:          连接地址，格式 host 或 host:port（默认端口 1521）
        username:     用户名
        password:     密码
        service_name: 服务名（与 sid 二选一，sid 优先）
        sid:          SID
        sql:          执行的 SQL 语句
        params:       参数值 dict（可选，{参数名: 值}）

    返回:
        读操作（SELECT）→ 结果行列表 list[dict]（键=列名）
        写操作（INSERT/UPDATE/DELETE）→ [{"affected": N}]

    异常:
        ValueError: url/username 缺失、sql 为空、oracledb 未安装
    """
    if not url or not username:
        raise ValueError("url 和 username 为必填参数")
    if not sql or not str(sql).strip():
        raise ValueError("sql 不能为空")
    # 同步 oracledb 操作丢到线程池，避免阻塞事件循环
    return await asyncio.to_thread(_exec_oracle_raw, url, username, password, service_name, sid, sql, params)


# ═══════════════════════════════════════════════════════════════
# 工具
# ═══════════════════════════════════════════════════════════════

def _safe_json(s) -> dict:
    """宽松解析 config_extra：dict 原样返回，字符串尝试 json.loads，失败返回 {}。"""
    if not s:
        return {}
    if isinstance(s, dict):
        return s
    try:
        return json.loads(s)
    except Exception:
        return {}
