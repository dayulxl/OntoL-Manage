"""
Redis 缓存模块 — 统一对外接口
---------------------------
有 Redis → 缓存命中，加速
无 Redis → 自动降级，不报错

对外接口:
    cache_get(key)              → str | None
    cache_set(key, value, ttl)  → None（静默失败）
    cache_delete(key)           → None（静默失败）
    cache_ping()                → bool（检查连通性）
"""

from typing import Optional
from uuid import uuid4

import redis.asyncio as aioredis
from redis.asyncio import Redis

# ── 内部 ──

_redis_client: Optional[Redis] = None

_RATE_LIMIT_SCRIPT = """
local current = redis.call('TIME')
local now = current[1] * 1000 + math.floor(current[2] / 1000)
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - tonumber(ARGV[1]))
local count = redis.call('ZCARD', KEYS[1])
if count >= tonumber(ARGV[2]) then
    return count + 1
end
redis.call('ZADD', KEYS[1], now, tostring(now) .. ':' .. ARGV[3])
redis.call('PEXPIRE', KEYS[1], ARGV[1])
return count + 1
"""


def _read_config() -> tuple[str, str | None]:
    """读取 Redis 连接配置。"""
    from config.settings import get_settings
    s = get_settings()
    return s.redis_uri, s.redis_password or None


async def _connect() -> Redis:
    """获取 Redis 连接（懒初始化，重连自动复用）。"""
    global _redis_client
    if _redis_client is None:
        url, pwd = _read_config()
        _redis_client = aioredis.from_url(
            url, password=pwd, encoding="utf-8", decode_responses=True,
            # 短超时兜底：Redis 未启动时快速失败降级，避免每个请求卡在连接握手
            socket_connect_timeout=1.0, socket_timeout=1.0,
        )
    return _redis_client


# ═══════════════════════════════════════════════════════════════
# 对外接口
# ═══════════════════════════════════════════════════════════════

async def cache_get(key: str) -> Optional[str]:
    """读取缓存。无 Redis 返回 None。"""
    try:
        c = await _connect()
        return await c.get(key)
    except Exception:
        return None


async def cache_set(key: str, value: str, ttl: int = 300) -> None:
    """写入缓存。无 Redis 静默跳过。"""
    try:
        c = await _connect()
        await c.set(key, value, ex=ttl)
    except Exception:
        pass


async def cache_delete(key: str) -> None:
    """删除缓存。无 Redis 静默跳过。"""
    try:
        c = await _connect()
        await c.delete(key)
    except Exception:
        pass


async def cache_ping() -> bool:
    """检查 Redis 连通性。"""
    try:
        c = await _connect()
        return await c.ping()
    except Exception:
        return False


async def rate_limit_hit(key: str, limit: int, window_ms: int = 60000) -> int | None:
    """Atomic sliding-window count; None means Redis is unavailable."""
    try:
        client = await _connect()
        return int(await client.eval(_RATE_LIMIT_SCRIPT, 1, key, window_ms, limit, uuid4().hex))
    except Exception:
        return None


async def cache_close() -> None:
    """关闭连接。"""
    global _redis_client
    if _redis_client:
        await _redis_client.close()
        _redis_client = None
