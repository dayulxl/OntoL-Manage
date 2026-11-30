"""
数据库驱动抽象协议 — 隔离具体数据库驱动。

切换数据库只需替换实现类（drivers/ 目录下），业务 Repo 零改动。

使用方式:
    from infrastructure.db.db_driver import DatabaseDriver
    from infrastructure.db.drivers.sqlite_driver import SQLiteDriver

    driver = SQLiteDriver("infrastructure/db/ontol.db")
    rows = await driver.fetchall("SELECT * FROM ontol_model WHERE delete_flag='0'")
"""

from abc import ABC, abstractmethod
from typing import Any, AsyncIterator, Optional, Sequence


class DatabaseDriver(ABC):
    """数据库驱动抽象协议。

    切换 SQLite / PostgreSQL / MySQL 只需实现此类。
    所有 SQL 执行统一通过此驱动，业务 Repo 不接触具体实现。

    同时提供 async 和 sync 两套接口：
      - async: execute / fetchone / fetchall （供 async Repo 使用）
      - sync:  execute_sync / fetchone_sync / fetchall_sync （供同步 business 函数使用）
    """

    @abstractmethod
    async def execute(self, sql: str, params: tuple = ()) -> Any:
        """[async] 执行 INSERT/UPDATE/DELETE，返回受影响行数或 lastrowid。"""
        ...

    @abstractmethod
    async def fetchone(self, sql: str, params: tuple = ()) -> Optional[dict]:
        """[async] 查询单条，返回 dict 或 None。"""
        ...

    @abstractmethod
    async def fetchall(self, sql: str, params: tuple = ()) -> list[dict]:
        """[async] 查询多条，返回 list[dict]。"""
        ...

    @abstractmethod
    async def transaction(self) -> AsyncIterator["DatabaseDriver"]:
        """[async] 上下文管理器：进入时 BEGIN，退出时 COMMIT/ROLLBACK。"""
        ...

    @abstractmethod
    async def close(self) -> None:
        """关闭连接 / 归还连接池。"""
        ...

    # ── 同步接口（供 business 层同步函数使用）──

    @abstractmethod
    def execute_sync(self, sql: str, params: tuple = ()) -> Any:
        """[sync] 执行 INSERT/UPDATE/DELETE，返回受影响行数或 lastrowid。"""
        ...

    @abstractmethod
    def fetchone_sync(self, sql: str, params: tuple = ()) -> Optional[dict]:
        """[sync] 查询单条，返回 dict 或 None。"""
        ...

    @abstractmethod
    def fetchall_sync(self, sql: str, params: tuple = ()) -> list[dict]:
        """[sync] 查询多条，返回 list[dict]。"""
        ...

    @abstractmethod
    def execute_transaction_sync(self, statements: Sequence[tuple[str, tuple]]) -> None:
        """[sync] 在同一个数据库事务中执行多条写语句。"""
        ...


# ═══════════════════════════════════════════════════════════════════════════
# 工厂函数 — 根据配置自动选择驱动
# ═══════════════════════════════════════════════════════════════════════════

_driver_instance: DatabaseDriver | None = None


def get_driver() -> DatabaseDriver:
    """
    获取业务数据库驱动实例 — ontol.db（单例）。

    用于：本体模型、领域模板、数据管道、上传日志、审核记录等所有业务表。

    根据 config/.env 中的 DB_TYPE 自动选择驱动：
      - "sqlite" → SQLiteDriver
      - "mysql"  → MySQLDriver (将来)
      - "oracle" → OracleDriver

    切换后所有通过本工厂获取 driver 的 Repo 零改动。
    """
    global _driver_instance
    if _driver_instance is None:
        from config.settings import get_settings

        settings = get_settings()
        db_type = settings.db_type

        if db_type == "sqlite":
            from infrastructure.db.drivers.sqlite_driver import SQLiteDriver

            _driver_instance = SQLiteDriver(settings.sqlite_db_path)
        elif db_type == "mysql":
            raise NotImplementedError(
                "MySQL driver not yet implemented. "
                "Create infrastructure/db/drivers/mysql_driver.py with MySQLDriver(DatabaseDriver)."
            )
        elif db_type == "oracle":
            from infrastructure.db.drivers.oracle_driver import OracleDriver

            _driver_instance = OracleDriver(
                host=settings.oracle_host,
                port=settings.oracle_port,
                user=settings.oracle_user,
                password=settings.oracle_password,
                service_name=settings.oracle_service_name,
                sid=settings.oracle_sid,
            )
        else:
            raise ValueError(f"Unsupported db_type: {db_type}. Supported: sqlite, mysql, oracle")

    return _driver_instance


_sys_driver_instance: DatabaseDriver | None = None


def get_sys_driver() -> DatabaseDriver:
    """获取系统管理数据库驱动实例 — ontol_sys.db（测试用）。"""
    global _sys_driver_instance
    if _sys_driver_instance is None:
        from config.settings import get_settings
        from infrastructure.db.drivers.sqlite_driver import SQLiteDriver

        settings = get_settings()
        _sys_driver_instance = SQLiteDriver(settings.sqlite_sys_db_path)
    return _sys_driver_instance


def reset_driver() -> None:
    """重置全局驱动实例（测试或热切换时用）。"""
    global _driver_instance
    if _driver_instance is not None:
        import asyncio
        try:
            asyncio.get_running_loop()
            asyncio.ensure_future(_driver_instance.close())
        except RuntimeError:
            pass
        _driver_instance = None
