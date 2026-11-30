"""
通用 Repository 基类（注入 DatabaseDriver）
==========================================
提供任意表的增删改查、分页、条件过滤、软删除、事务支持。

架构角色（参见 ARCHITECTURE.md §3a 数据库抽象层）：
    本类属于「业务 Repo」层。通过构造注入 DatabaseDriver 实例，
    所有 SQL 执行委托给 backend，不直接 import 任何具体数据库驱动。

切换数据库时：
    注入 SQLiteDriver → 用 SQLite
    注入 MySQLBackend → 用 MySQL
    本类逻辑零改动。

使用方式:
    from infrastructure.db.drivers.sqlite_driver import SQLiteDriver
    from infrastructure.db.base_repo import BaseRepository

    backend = SQLiteDriver("infrastructure/db/ontol.db")
    repo = BaseRepository(backend, "ontol_model")
    rows = await repo.list_rows(where={"ontol_data_type": "M_ENTITY"}, limit=50)
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional, Union

from infrastructure.db.db_driver import DatabaseDriver

WhereValue = Union[str, int, float, bool, None]
WhereClause = dict[str, WhereValue]


class BaseRepository:
    """
    通用异步 CRUD 仓库（注入 DatabaseDriver）。

    参数:
        backend:     DatabaseDriver 实例（SQLiteDriver / MySQLBackend）。
        table:       表名。
        pk:          主键列名 (默认 "id")。
        soft_delete: 是否启用逻辑删除 (delete_flag 列, 默认 False)。
        auto_timestamps: 是否自动管理 create_time / update_time (默认 True)。
    """

    def __init__(
        self,
        backend: DatabaseDriver,
        table: str,
        *,
        pk: str = "id",
        soft_delete: bool = False,
        auto_timestamps: bool = True,
    ):
        self._backend = backend
        self._table = table
        self._pk = pk
        self._soft_delete = soft_delete
        self._auto_ts = auto_timestamps

    # ==================================================================
    # 内部工具
    # ==================================================================

    def _now(self) -> str:
        """返回当前 UTC 时间字符串。统一走 DateUtils。"""
        from business.tool.dateUtils import DateUtils
        return DateUtils.now()

    # ==================================================================
    # 同步接口 — 供同步 business 函数使用，跟 async 版逻辑一致
    # 不再需要 business 层自己写 execute_sync/fetchall_sync
    # ==================================================================

    # ── CREATE ──

    def insert_sync(self, data: dict) -> dict:
        """[sync] 插入一行，返回完整行。"""
        if self._auto_ts:
            data.setdefault("create_time", self._now())
        columns = list(data.keys())
        values = tuple(data.values())
        placeholders = ", ".join("?" for _ in values)
        quoted = ", ".join(f'"{col}"' for col in columns)  # 防保留字 (order/check 等)
        sql = f"INSERT INTO {self._table} ({quoted}) VALUES ({placeholders})"
        self._backend.execute_sync(sql, values)
        # 用 rowid 回查
        rowid = self._backend.execute_sync("SELECT last_insert_rowid()")
        if rowid:
            return self.get_by_id_sync(rowid) or data
        return data

    # ── READ ──

    def get_by_id_sync(self, pk_value: Any, *, include_deleted: bool = False) -> dict | None:
        """[sync] 按主键获取一行。"""
        where, params = self._where_clause({self._pk: pk_value}, include_deleted=include_deleted)
        sql = f"SELECT * FROM {self._table}{where} LIMIT 1"
        return self._backend.fetchone_sync(sql, tuple(params))

    def list_rows_sync(
        self, *, where: WhereClause | None = None, order_by: str | None = None,
        limit: int = 200, offset: int = 0, include_deleted: bool = False,
    ) -> list[dict]:
        """[sync] 查询列表（支持等值过滤、排序、分页）。"""
        clause, params = self._where_clause(where, include_deleted=include_deleted)
        order = f" ORDER BY {order_by}" if order_by else ""
        sql = f"SELECT * FROM {self._table}{clause}{order} LIMIT {limit} OFFSET {offset}"
        return self._backend.fetchall_sync(sql, tuple(params))

    def count_sync(self, *, where: WhereClause | None = None, include_deleted: bool = False) -> int:
        """[sync] 统计行数。"""
        clause, params = self._where_clause(where, include_deleted=include_deleted)
        sql = f"SELECT count(*) AS cnt FROM {self._table}{clause}"
        row = self._backend.fetchone_sync(sql, tuple(params))
        return row["cnt"] if row else 0

    # ── UPDATE ──

    def update_sync(self, pk_value: Any, data: dict, *, where: WhereClause | None = None) -> bool:
        """[sync] 按主键更新一行，返回是否成功。"""
        if not data:
            return False
        if self._auto_ts and "update_time" not in data:
            data["update_time"] = self._now()
        columns = list(data.keys())
        values = list(data.values())
        sets = ", ".join(f'"{col}" = ?' for col in columns)  # 防保留字
        conditions: list[str] = [f"{self._pk} = ?"]
        values.append(pk_value)
        if where:
            for col, val in where.items():
                if val is None:
                    conditions.append(f"{col} IS NULL")
                else:
                    conditions.append(f"{col} = ?")
                    values.append(val)
        sql = f"UPDATE {self._table} SET {sets} WHERE {' AND '.join(conditions)}"
        self._backend.execute_sync(sql, tuple(values))
        return True

    def update_where_sync(self, data: dict, where: WhereClause) -> bool:
        """[sync] 按条件批量更新。"""
        if not data:
            return False
        if self._auto_ts and "update_time" not in data:
            data["update_time"] = self._now()
        clause, params = self._where_clause(where)
        sets = ", ".join(f'"{col}" = ?' for col in data)  # 防保留字
        values = list(data.values()) + params
        sql = f"UPDATE {self._table} SET {sets}{clause}"
        self._backend.execute_sync(sql, tuple(values))
        return True

    # ── DELETE ──

    def delete_sync(self, pk_value: Any, *, soft: bool | None = None) -> bool:
        """[sync] 删除一行（默认软删除）。"""
        use_soft = soft if soft is not None else self._soft_delete
        if use_soft:
            sql = f"UPDATE {self._table} SET delete_flag = '1' WHERE {self._pk} = ?"
        else:
            sql = f"DELETE FROM {self._table} WHERE {self._pk} = ?"
        self._backend.execute_sync(sql, (pk_value,))
        return True

    # ── UPSERT ──

    def upsert_sync(self, data: dict, conflict_columns: list[str], *, update_columns: list[str] | None = None) -> dict:
        """[sync] INSERT OR REPLACE（SQLite 方言）。"""
        if self._auto_ts:
            data.setdefault("create_time", self._now())
            data.setdefault("update_time", self._now())
        columns = list(data.keys())
        values = tuple(data.values())
        placeholders = ", ".join("?" for _ in values)
        conflict = ", ".join(conflict_columns)
        if update_columns is None:
            update_columns = [c for c in columns if c not in conflict_columns]
        update_sets = ", ".join(f'"{c}" = excluded.{c}' for c in update_columns)  # 防保留字
        sql = (
            f"INSERT INTO {self._table} ({', '.join(f'\"{c}\"' for c in columns)}) VALUES ({placeholders}) "
            f"ON CONFLICT ({conflict}) DO UPDATE SET {update_sets}"
        )
        self._backend.execute_sync(sql, values)
        pk_val = data.get(self._pk)
        if pk_val:
            return self.get_by_id_sync(pk_val) or data
        return data

    # ── 原始 SQL ──

    def execute_raw_sync(self, sql: str, *params: Any) -> list[dict]:
        """[sync] 执行只读 SQL，返回 list[dict]。"""
        return self._backend.fetchall_sync(sql, params)

    def execute_write_sync(self, sql: str, *params: Any) -> Any:
        """[sync] 执行写 SQL，返回受影响行数。"""
        return self._backend.execute_sync(sql, params)

    def _where_clause(
        self,
        where: Optional[WhereClause] = None,
        *,
        include_deleted: bool = False,
        params: Optional[list] = None,
    ) -> tuple[str, list]:
        """构建参数化 WHERE 子句。"""
        if params is None:
            params = []

        conditions: list[str] = []

        if self._soft_delete and not include_deleted:
            conditions.append("delete_flag = '0'")

        if where:
            for col, val in where.items():
                if val is None:
                    conditions.append(f"{col} IS NULL")
                else:
                    conditions.append(f"{col} = ?")
                    params.append(val)

        clause = (" WHERE " + " AND ".join(conditions)) if conditions else ""
        return clause, params

    # ==================================================================
    # CREATE
    # ==================================================================

    async def insert(self, data: dict) -> dict:
        """插入一行，返回完整行。"""
        if self._auto_ts:
            data.setdefault("create_time", self._now())

        columns = list(data.keys())
        values = tuple(data.values())
        placeholders = ", ".join("?" for _ in values)

        sql = (
            f"INSERT INTO {self._table} ({', '.join(f'\"{c}\"' for c in columns)}) "
            f"VALUES ({placeholders})"
        )
        await self._backend.execute(sql, values)

        # SQLite 不支持 RETURNING，用 lastrowid 回查
        rowid = await self._backend.execute(
            "SELECT last_insert_rowid()"
        )
        if rowid:
            return await self.get_by_id(rowid) or data
        return data

    # ==================================================================
    # READ
    # ==================================================================

    async def get_by_id(
        self,
        pk_value: Any,
        *,
        include_deleted: bool = False,
    ) -> Optional[dict]:
        """按主键获取一行。"""
        where, params = self._where_clause(
            {self._pk: pk_value},
            include_deleted=include_deleted,
        )
        sql = f"SELECT * FROM {self._table}{where} LIMIT 1"
        return await self._backend.fetchone(sql, tuple(params))

    async def list_rows(
        self,
        *,
        where: Optional[WhereClause] = None,
        order_by: Optional[str] = None,
        limit: int = 200,
        offset: int = 0,
        include_deleted: bool = False,
    ) -> list[dict]:
        """查询列表（支持等值过滤、排序、分页）。"""
        clause, params = self._where_clause(where, include_deleted=include_deleted)
        order = f" ORDER BY {order_by}" if order_by else ""
        limit_clause = f" LIMIT {limit} OFFSET {offset}"

        sql = f"SELECT * FROM {self._table}{clause}{order}{limit_clause}"
        return await self._backend.fetchall(sql, tuple(params))

    async def search(
        self,
        keyword: str,
        columns: list[str],
        *,
        extra_where: Optional[WhereClause] = None,
        order_by: Optional[str] = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[dict]:
        """多列模糊搜索 (LIKE)。"""
        conditions: list[str] = []
        params: list = []

        if self._soft_delete:
            conditions.append("delete_flag = '0'")

        like_clauses = [f"{c} LIKE ?" for c in columns]
        conditions.append("(" + " OR ".join(like_clauses) + ")")
        params.append(f"%{keyword}%")

        if extra_where:
            for col, val in extra_where.items():
                if val is None:
                    conditions.append(f"{col} IS NULL")
                else:
                    conditions.append(f"{col} = ?")
                    params.append(val)

        where = " WHERE " + " AND ".join(conditions)
        order = f" ORDER BY {order_by}" if order_by else ""

        sql = f"SELECT * FROM {self._table}{where}{order} LIMIT {limit} OFFSET {offset}"
        return await self._backend.fetchall(sql, tuple(params))

    async def count(
        self,
        *,
        where: Optional[WhereClause] = None,
        include_deleted: bool = False,
    ) -> int:
        """统计行数。"""
        clause, params = self._where_clause(where, include_deleted=include_deleted)
        sql = f"SELECT count(*) AS cnt FROM {self._table}{clause}"
        row = await self._backend.fetchone(sql, tuple(params))
        return row["cnt"] if row else 0

    async def exists(self, pk_value: Any) -> bool:
        """检查主键是否存在。"""
        r = await self.get_by_id(pk_value)
        return r is not None

    # ==================================================================
    # UPDATE
    # ==================================================================

    async def update(
        self,
        pk_value: Any,
        data: dict,
        *,
        where: Optional[WhereClause] = None,
    ) -> bool:
        """按主键更新一行，返回是否成功。"""
        if not data:
            return False

        if self._auto_ts and "update_time" not in data:
            data["update_time"] = self._now()

        columns = list(data.keys())
        values = list(data.values())
        sets = ", ".join(f'"{col}" = ?' for col in columns)  # 防保留字

        conditions: list[str] = [f"{self._pk} = ?"]
        values.append(pk_value)

        if where:
            for col, val in where.items():
                if val is None:
                    conditions.append(f"{col} IS NULL")
                else:
                    conditions.append(f"{col} = ?")
                    values.append(val)

        sql = (
            f"UPDATE {self._table} "
            f"SET {sets} "
            f"WHERE {' AND '.join(conditions)}"
        )
        await self._backend.execute(sql, tuple(values))

        # 查询更新后的行
        return True

    # ==================================================================
    # DELETE
    # ==================================================================

    async def delete(
        self,
        pk_value: Any,
        *,
        soft: bool | None = None,
    ) -> bool:
        """删除一行（默认软删除）。"""
        use_soft = soft if soft is not None else self._soft_delete

        if use_soft:
            sql = f"UPDATE {self._table} SET delete_flag = '1' WHERE {self._pk} = ?"
        else:
            sql = f"DELETE FROM {self._table} WHERE {self._pk} = ?"

        await self._backend.execute(sql, (pk_value,))
        return True

    async def delete_where(
        self,
        where: WhereClause,
        *,
        soft: bool | None = None,
    ) -> int:
        """批量删除（按条件）。返回删除行数。"""
        use_soft = soft if soft is not None else self._soft_delete
        clause, params = self._where_clause(where, include_deleted=True)

        if use_soft:
            sql = f"UPDATE {self._table} SET delete_flag = '1'{clause}"
        else:
            sql = f"DELETE FROM {self._table}{clause}"

        result = await self._backend.execute(sql, tuple(params))
        return result if isinstance(result, int) else 0

    # ==================================================================
    # UPSERT
    # ==================================================================

    async def upsert(
        self,
        data: dict,
        conflict_columns: list[str],
        *,
        update_columns: Optional[list[str]] = None,
    ) -> dict:
        """INSERT OR REPLACE（SQLite 方言）。"""
        if self._auto_ts:
            data.setdefault("create_time", self._now())
            data.setdefault("update_time", self._now())

        columns = list(data.keys())
        values = tuple(data.values())
        placeholders = ", ".join("?" for _ in values)

        conflict = ", ".join(conflict_columns)
        if update_columns is None:
            update_columns = [c for c in columns if c not in conflict_columns]
        update_sets = ", ".join(f'"{c}" = excluded.{c}' for c in update_columns)  # 防保留字

        sql = (
            f"INSERT INTO {self._table} ({', '.join(f'\"{c}\"' for c in columns)}) "
            f"VALUES ({placeholders}) "
            f"ON CONFLICT ({conflict}) "
            f"DO UPDATE SET {update_sets}"
        )
        await self._backend.execute(sql, values)

        # 回查
        pk_val = data.get(self._pk)
        if pk_val:
            return await self.get_by_id(pk_val) or data
        return data

    # ==================================================================
    # 原始 SQL
    # ==================================================================

    async def execute_raw(self, sql: str, *params: Any) -> list[dict]:
        """执行只读 SQL，返回 list[dict]。"""
        return await self._backend.fetchall(sql, params)
