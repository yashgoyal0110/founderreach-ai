from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

import redis

from app.core.config import get_settings


class RateLimiter:
    """Fixed/sliding window rate limiter using Redis when reachable, else thread-safe in-memory store."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._redis: redis.Redis | None = None
        try:
            client = redis.Redis.from_url(get_settings().REDIS_URL, socket_connect_timeout=0.5, socket_timeout=0.5)
            client.ping()
            self._redis = client
        except Exception:
            self._redis = None

    def allow(self, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
        """Returns (allowed, remaining)."""
        now = time.time()
        if self._redis is not None:
            try:
                rkey = f"rl:{key}:{int(now // window_seconds)}"
                count = self._redis.incr(rkey)
                if count == 1:
                    self._redis.expire(rkey, window_seconds + 1)
                remaining = max(0, limit - int(count))
                return int(count) <= limit, remaining
            except Exception:
                pass

        with self._lock:
            q = self._buckets[key]
            cutoff = now - window_seconds
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                return False, 0
            q.append(now)
            return True, max(0, limit - len(q))


rate_limiter = RateLimiter()
