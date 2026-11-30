"""
Oracle 驱动 — 实现 DatabaseDriver 抽象协议。

封装 python-oracledb 的方言差异，上层 Repo 通过 DatabaseDriver 接口调用，
不直接 import oracledb。

使用 thin 模式（纯 Python 协议，无需 Oracle Instant Client），符合项目信创规范：
  - 纯 Python 优先（thin 模式协议层纯 Python 实现）
  - 内网离线可部署（无额外系统级客户端依赖）
  - 信创兼容（Linux aarch64 / loongarch64）

方言差异处理（相对 SQLiteDriver）：
  1. 占位符：SQLite 用 `?`，Oracle 用 `:N`（位置绑定）→ `_convert_qmark()` 转换
  2. 返回值：SQLite `lastrowid` 语义 → Oracle 用 `rowcount`（受影响行数）
  3. 列名：oracledb 无 DictCursor，需用 description 手工映射 Row→dict
"""

import asyncio
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Optional, Sequence

# oracledb 需顶层导入：python-oracledb 存在循环导入（connection.py 反向 import oracledb），
# 若放函数内懒加载，多线程并发首次 import 时会拿到半初始化模块，报
# "partially initialized module 'oracledb' has no attribute 'errors'"。
import oracledb

from infrastructure.db.db_driver import DatabaseDriver


class OracleDriver(DatabaseDriver):
    """Oracle 数据库驱动实现（python-oracledb thin 模式）。

    同时提供 async 和 sync 两套接口：
      - async: 供 async Repo（base_repo.py / ontology_repo.py）使用
      - sync:  供同步 business 函数使用

    每次操作在独立连接中执行（with 语句），操作完成后自动关闭。
    """

    def __init__(self, host: str, port: int, user: str, password: str,
                 service_name: str = "", sid: str = ""):
        # 连接参数 — host/port/service_name/sid 组成 Oracle DSN
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.service_name = service_name
        self.sid = sid

    # ════════════════════════════════════════════════════════════
    # 连接 & 方言转换
    # ════════════════════════════════════════════════════════════

    def _connect(self):
        """[sync] 建立 oracledb 连接（thin 模式，无需 Instant Client）。"""
        # 服务名优先，其次 SID，两者皆无用空 DSN 兜底
        if self.sid:
            dsn = oracledb.makedsn(self.host, self.port, sid=self.sid)
        elif self.service_name:
            dsn = oracledb.makedsn(self.host, self.port, service_name=self.service_name)
        else:
            dsn = oracledb.makedsn(self.host, self.port)
        return oracledb.connect(user=self.user, password=self.password, dsn=dsn)

    @staticmethod
    def _convert_qmark(sql: str) -> str:
        """把 SQLite 的 `?` 占位符转换为 Oracle 的 `:N` 位置占位符。

        跳过单引号字符串字面量内的 `?`（避免误转换），其余 `?` 按出现顺序编号 `:1 :2 ...`。
        处理 `''` 转义（字面量内的单引号不切换引号状态）。
        """
        out: list[str] = []
        idx = 0       # 占位符序号（Oracle 从 :1 开始）
        in_str = False  # 是否处于单引号字符串字面量内
        i = 0
        n = len(sql)
        while i < n:
            ch = sql[i]
            if ch == "'":
                out.append(ch)
                # `''` 转义：字面量内的单引号，不切换引号状态
                if in_str and i + 1 < n and sql[i + 1] == "'":
                    out.append("'")
                    i += 2
                    continue
                in_str = not in_str
                i += 1
                continue
            if ch == "?" and not in_str:
                idx += 1
                out.append(f":{idx}")
            else:
                out.append(ch)
            i += 1
        return "".join(out)

    # ════════════════════════════════════════════════════════════
    # DatabaseDriver — Async 接口
    # ════════════════════════════════════════════════════════════

    async def execute(self, sql: str, params: tuple = ()) -> Any:
        """[async] INSERT/UPDATE/DELETE，返回受影响行数（rowcount）。"""
        return await asyncio.to_thread(self._connect_and_execute, sql, params)

    async def fetchone(self, sql: str, params: tuple = ()) -> Optional[dict]:
        """[async] 查询单行。"""
        return await asyncio.to_thread(self._connect_and_fetchone, sql, params)

    async def fetchall(self, sql: str, params: tuple = ()) -> list[dict]:
        """[async] 查询多行。"""
        return await asyncio.to_thread(self._connect_and_fetchall, sql, params)

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator["OracleDriver"]:
        """[async] Oracle 事务。"""
        conn = self._connect()
        try:
            yield self
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    async def close(self) -> None:
        """Oracle 无连接池，空操作。"""
        pass

    # ════════════════════════════════════════════════════════════
    # DatabaseDriver — Sync 接口（供 business 层同步函数使用）
    # ════════════════════════════════════════════════════════════

    def execute_sync(self, sql: str, params: tuple = ()) -> Any:
        """[sync] INSERT/UPDATE/DELETE，返回受影响行数（rowcount）。"""
        return self._connect_and_execute(sql, params)

    def fetchone_sync(self, sql: str, params: tuple = ()) -> Optional[dict]:
        """[sync] 查询单行。"""
        return self._connect_and_fetchone(sql, params)

    def fetchall_sync(self, sql: str, params: tuple = ()) -> list[dict]:
        """[sync] 查询多行。"""
        return self._connect_and_fetchall(sql, params)

    def execute_transaction_sync(self, statements: Sequence[tuple[str, tuple]]) -> None:
        """在一个 Oracle 事务中顺序执行写语句，任一失败则整体回滚。"""
        conn = self._connect()
        try:
            cursor = conn.cursor()
            for sql, params in statements:
                cursor.execute(self._convert_qmark(sql), params)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ════════════════════════════════════════════════════════════
    # 内部 impl — 每次操作独立连接，finally 自动关闭
    # ════════════════════════════════════════════════════════════

    def _connect_and_execute(self, sql: str, params: tuple = ()) -> Any:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(self._convert_qmark(sql), params)
            conn.commit()
            return cur.rowcount
        finally:
            conn.close()

    def _connect_and_fetchone(self, sql: str, params: tuple = ()) -> Optional[dict]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(self._convert_qmark(sql), params)
            row = cur.fetchone()
            if row is None:
                return None
            cols = [d[0] for d in cur.description]
            return dict(zip(cols, row))
        finally:
            conn.close()

    def _connect_and_fetchall(self, sql: str, params: tuple = ()) -> list[dict]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(self._convert_qmark(sql), params)
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in rows]
        finally:
            conn.close()
