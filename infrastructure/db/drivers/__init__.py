"""数据库驱动实现 — 每个驱动独立实现 DatabaseDriver 接口。

切换示例:
    # SQLite (当前)
    from infrastructure.db.drivers.sqlite_driver import SQLiteDriver
    driver = SQLiteDriver(db_path="infrastructure/db/ontol.db")

    # MySQL (将来)
    from infrastructure.db.drivers.mysql_driver import MySQLDriver
    driver = MySQLDriver(host="...", port=3306, user="...", password="...", database="ontol")

    # Oracle
    from infrastructure.db.drivers.oracle_driver import OracleDriver
    driver = OracleDriver(host="...", port=1521, user="...", password="...", service_name="ORCL")
"""

from infrastructure.db.drivers.sqlite_driver import SQLiteDriver
from infrastructure.db.drivers.oracle_driver import OracleDriver

__all__ = ["SQLiteDriver", "OracleDriver"]
