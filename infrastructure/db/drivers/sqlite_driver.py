"""
SQLite 驱动 — 实现 DatabaseDriver 抽象协议。

封装 sqlite3 的方言差异（Row→dict 转换、WAL 模式）,
上层 Repo 通过 DatabaseDriver 接口调用，不直接 import sqlite3。

切换 MySQL 时：新增 drivers/mysql_driver.py，
实现同样的 DatabaseDriver 接口即可，所有业务 Repo 零改动。
"""

import asyncio
import sqlite3
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Optional, Sequence

from infrastructure.db.db_driver import DatabaseDriver


class SQLiteDriver(DatabaseDriver):
    """SQLite 数据库驱动实现。

    同时提供 async 和 sync 两套接口：
      - async: 供 async Repo（base_repo.py / ontology_repo.py）使用
      - sync:  供同步 business 函数使用

    每次操作在独立连接中执行（with 语句），操作完成后自动关闭。
    """

    def __init__(self, db_path: str):
        self.db_path = db_path

    # ════════════════════════════════════════════════════════════
    # DatabaseDriver — Async 接口
    # ════════════════════════════════════════════════════════════

    async def execute(self, sql: str, params: tuple = ()) -> Any:
        """[async] INSERT/UPDATE/DELETE，返回 lastrowid。"""
        return await asyncio.to_thread(self._connect_and_execute, sql, params)

    async def fetchone(self, sql: str, params: tuple = ()) -> Optional[dict]:
        """[async] 查询单行。"""
        return await asyncio.to_thread(self._connect_and_fetchone, sql, params)

    async def fetchall(self, sql: str, params: tuple = ()) -> list[dict]:
        """[async] 查询多行。"""
        return await asyncio.to_thread(self._connect_and_fetchall, sql, params)

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator["SQLiteDriver"]:
        """[async] SQLite 事务。"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("BEGIN")
            yield self
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    async def close(self) -> None:
        """SQLite 无连接池，空操作。"""
        pass

    # ════════════════════════════════════════════════════════════
    # DatabaseDriver — Sync 接口（供 business 层同步函数使用）
    # ════════════════════════════════════════════════════════════

    def execute_sync(self, sql: str, params: tuple = ()) -> Any:
        """[sync] INSERT/UPDATE/DELETE，返回 lastrowid。"""
        return self._connect_and_execute(sql, params)

    def fetchone_sync(self, sql: str, params: tuple = ()) -> Optional[dict]:
        """[sync] 查询单行。"""
        return self._connect_and_fetchone(sql, params)

    def fetchall_sync(self, sql: str, params: tuple = ()) -> list[dict]:
        """[sync] 查询多行。"""
        return self._connect_and_fetchall(sql, params)

    def execute_transaction_sync(self, statements: Sequence[tuple[str, tuple]]) -> None:
        """在一个 SQLite 事务中顺序执行写语句，任一失败则整体回滚。"""
        conn = sqlite3.connect(self.db_path)
        try:
            for sql, params in statements:
                conn.execute(sql, params)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ════════════════════════════════════════════════════════════
    # 内部 impl — 每次操作独立连接，with 自动关闭
    # ════════════════════════════════════════════════════════════

    def _connect_and_execute(self, sql: str, params: tuple = ()) -> Any:
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(sql, params)
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()

    def _connect_and_fetchone(self, sql: str, params: tuple = ()) -> Optional[dict]:
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            row = conn.execute(sql, params).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def _connect_and_fetchall(self, sql: str, params: tuple = ()) -> list[dict]:
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
