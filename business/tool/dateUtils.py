"""
时间工具类
========
提供全系统统一的时间获取接口。

使用方式:
    from business.tool.dateUtils import DateUtils
    DateUtils.now()           →  "2026-07-18 10:00:00"  (UTC，SQLite 格式)
    DateUtils.compact()       →  "20260718100000"        (紧凑格式，编码用)
    DateUtils.timestamp()     →  1752818400               (Unix秒，图数据库)
    DateUtils.timestampMs()   →  1752818400123            (Unix毫秒)
"""

from datetime import datetime, timezone


class DateUtils:
    """UTC 时间工具类 — 纯静态方法，不依赖服务器本地时区。

    所有格式化方法均通过调用 _utcNow() 获取同一时刻，
    保证一次调用内多个格式之间的时间一致性。
    """

    # ── 通用底层：获取当前 UTC 时刻 ──

    @staticmethod
    def _utcNow() -> datetime:
        """获取当前 UTC 时间（datetime 对象）。

        所有公开格式化方法均调用此函数，是系统时间获取的唯一入口。
        """
        return datetime.now(timezone.utc)

    # ── 字符串格式 ──

    @staticmethod
    def now() -> str:
        """当前 UTC 时间字符串，匹配 SQLite datetime('now') 格式。"""
        return DateUtils._utcNow().strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def compact() -> str:
        """当前 UTC 时间紧凑字符串 "YYYYMMDDHHMMSS"，用于编码生成。"""
        return DateUtils._utcNow().strftime("%Y%m%d%H%M%S")

    # ── 数值格式 ──

    @staticmethod
    def timestamp() -> int:
        """当前 Unix 时间戳（秒级 int64），用于 Memgraph 节点/边。"""
        return int(DateUtils._utcNow().timestamp())

    @staticmethod
    def timestampMs() -> int:
        """当前 Unix 时间戳（毫秒级 int64）。"""
        return int(DateUtils._utcNow().timestamp() * 1000)

    # ── 日期对象 — 供 JWT/时间运算等需要 datetime 对象的场景 ──

    @staticmethod
    def utcNow() -> "datetime":
        """当前 UTC datetime 对象（公开接口，替代 datetime.now(tz=timezone.utc)）。

        供需要 datetime 对象进行加减运算的场景（如 JWT 签发）。
        禁止外部直接 import datetime / timezone。
        """
        return DateUtils._utcNow()

    @staticmethod
    def isoFormat() -> str:
        """当前 UTC 时间 ISO 8601 格式字符串 "YYYY-MM-DDTHH:MM:SSZ"。

        用于 API JSON 响应的 timestamp 字段。
        """
        return DateUtils._utcNow().strftime("%Y-%m-%dT%H:%M:%SZ")

    @staticmethod
    def futureSeconds(seconds: int) -> "datetime":
        """当前 UTC 时间 + N 秒后的 datetime 对象，用于过期时间计算。"""
        from datetime import timedelta
        return DateUtils._utcNow() + timedelta(seconds=seconds)

    @staticmethod
    def futureMinutes(minutes: int) -> "datetime":
        """当前 UTC 时间 + N 分钟后的 datetime 对象，用于过期时间计算。"""
        from datetime import timedelta
        return DateUtils._utcNow() + timedelta(minutes=minutes)
