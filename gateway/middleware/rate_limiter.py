"""API sliding-window rate limiting with Redis and a local fallback."""

import asyncio
import hashlib
import time
from collections import OrderedDict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from config.settings import get_settings
from infrastructure.cache.redis import rate_limit_hit


class RateLimiterMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self._local_hits: OrderedDict[str, deque[float]] = OrderedDict()
        self._local_lock = asyncio.Lock()
        self._redis_retry_at = 0.0

    async def _local_allow(self, key: str, limit: int, now: float) -> bool:
        async with self._local_lock:
            hits = self._local_hits.setdefault(key, deque())
            while hits and hits[0] <= now - 60:
                hits.popleft()
            self._local_hits.move_to_end(key)
            if len(hits) >= limit:
                return False
            hits.append(now)
            if len(self._local_hits) > 10000:
                self._local_hits.popitem(last=False)
            return True

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if not (path.startswith("/api/") or path.startswith("/v1/")):
            return await call_next(request)
        if path in {"/api/v1/health", "/api/v1/ready"}:
            return await call_next(request)

        limit = get_settings().rate_limit_per_minute
        if limit <= 0:
            return await call_next(request)

        subject = f"ip:{request.client.host if request.client else 'unknown'}"
        key = "rate-limit:" + hashlib.sha256(subject.encode()).hexdigest()
        now = time.monotonic()
        count = None
        if now >= self._redis_retry_at:
            count = await rate_limit_hit(key, limit)
            if count is None:
                self._redis_retry_at = now + 30

        allowed = count <= limit if count is not None else await self._local_allow(key, limit, now)
        if not allowed:
            return JSONResponse(
                {"detail": "请求过于频繁，请稍后重试"}, status_code=429,
                headers={"Retry-After": "60"},
            )
        return await call_next(request)
