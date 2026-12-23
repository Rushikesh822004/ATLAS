"""
ATLAS Backend — Distributed Rate Limiter
Redis-backed fixed-window rate limiter with bounded TTL and a bounded
in-memory fallback when Redis is unavailable or unconfigured.
"""
from __future__ import annotations

import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after_seconds: int


class RateLimiter:
    """
    Rate limiter supporting Redis (via redis.asyncio) with automatic bounded
    in-memory fallback so Redis outages never cause HTTP 500 or unbounded memory growth.
    """

    def __init__(
        self,
        redis_url: str | None = None,
        *,
        max_memory_keys: int = 10_000,
        redis_client: Any = None,
    ) -> None:
        self._redis_url = (redis_url or "").strip()
        self._max_memory_keys = max(100, max_memory_keys)
        self._redis_client = redis_client
        self._redis_init_attempted = redis_client is not None
        # Maps key -> (count, window_expires_at_epoch)
        self._memory_store: OrderedDict[str, tuple[int, float]] = OrderedDict()

    def _get_redis(self) -> Any | None:
        if self._redis_client is not None:
            return self._redis_client
        if self._redis_init_attempted or not self._redis_url:
            return None
        self._redis_init_attempted = True
        try:
            import redis.asyncio as aioredis  # type: ignore

            self._redis_client = aioredis.from_url(
                self._redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=0.5,
                socket_timeout=0.5,
            )
        except Exception as exc:
            logger.warning("rate_limiter_redis_unavailable_using_memory", reason=type(exc).__name__)
            self._redis_client = None
        return self._redis_client

    async def check(
        self,
        *,
        bucket: str,
        client_id: str,
        limit: int,
        window_seconds: int = 60,
    ) -> RateLimitResult:
        """Check and increment the request counter for (bucket, client_id)."""
        safe_limit = max(1, limit)
        safe_window = max(1, window_seconds)
        now = time.time()
        window_id = int(now // safe_window)
        redis_key = f"atlas:rl:{bucket}:{client_id}:{window_id}"

        redis_conn = self._get_redis()
        if redis_conn is not None:
            try:
                pipe = redis_conn.pipeline()
                pipe.incr(redis_key)
                pipe.expire(redis_key, safe_window + 1, nx=True)
                count, _ = await pipe.execute()
                ttl = int(safe_window - (now % safe_window)) or 1
                if int(count) > safe_limit:
                    return RateLimitResult(allowed=False, remaining=0, retry_after_seconds=max(1, ttl))
                return RateLimitResult(
                    allowed=True,
                    remaining=max(0, safe_limit - int(count)),
                    retry_after_seconds=0,
                )
            except Exception as exc:
                logger.warning("rate_limiter_redis_error_fallback", bucket=bucket, reason=type(exc).__name__)

        return self._check_memory(
            key=f"{bucket}:{client_id}:{window_id}",
            limit=safe_limit,
            window_seconds=safe_window,
            now=now,
        )

    def _check_memory(
        self,
        *,
        key: str,
        limit: int,
        window_seconds: int,
        now: float,
    ) -> RateLimitResult:
        # Evict expired entries from the front (oldest windows first)
        while self._memory_store:
            oldest_key, (_, exp_ts) = next(iter(self._memory_store.items()))
            if exp_ts <= now:
                self._memory_store.pop(oldest_key, None)
            else:
                break

        entry = self._memory_store.get(key)
        if entry is None or entry[1] <= now:
            expires_at = (int(now // window_seconds) + 1) * window_seconds
            count = 1
        else:
            count = entry[0] + 1
            expires_at = entry[1]

        self._memory_store[key] = (count, expires_at)
        self._memory_store.move_to_end(key)

        while len(self._memory_store) > self._max_memory_keys:
            self._memory_store.popitem(last=False)

        if count > limit:
            retry_after = max(1, int(expires_at - now) or 1)
            return RateLimitResult(allowed=False, remaining=0, retry_after_seconds=retry_after)
        return RateLimitResult(allowed=True, remaining=max(0, limit - count), retry_after_seconds=0)
