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
        self._mem_locks: dict[str, tuple[str, float]] = {}
        self._redis: redis.Redis | None = None
        try:
            client = redis.Redis.from_url(get_settings().REDIS_URL, socket_connect_timeout=0.5, socket_timeout=0.5)
            client.ping()
            self._redis = client
        except Exception:
            self._redis = None

    def acquire_lock(self, key: str, token: str, ttl_seconds: int = 180) -> bool:
        if self._redis is not None:
            try:
                return bool(self._redis.set(f"lock:{key}", token, nx=True, ex=ttl_seconds))
            except Exception:
                pass
        now = time.time()
        with self._lock:
            existing = self._mem_locks.get(key)
            if existing and existing[1] > now and existing[0] != token:
                return False
            self._mem_locks[key] = (token, now + ttl_seconds)
            return True

    def refresh_lock(self, key: str, token: str, ttl_seconds: int = 180) -> None:
        if self._redis is not None:
            try:
                rkey = f"lock:{key}"
                cur = self._redis.get(rkey)
                if cur is not None and cur.decode("utf-8", errors="ignore") == token:
                    self._redis.expire(rkey, ttl_seconds)
                return
            except Exception:
                pass
        with self._lock:
            existing = self._mem_locks.get(key)
            if existing and existing[0] == token:
                self._mem_locks[key] = (token, time.time() + ttl_seconds)

    def release_lock(self, key: str, token: str) -> None:
        if self._redis is not None:
            try:
                rkey = f"lock:{key}"
                cur = self._redis.get(rkey)
                if cur is not None and cur.decode("utf-8", errors="ignore") == token:
                    self._redis.delete(rkey)
                return
            except Exception:
                pass
        with self._lock:
            existing = self._mem_locks.get(key)
            if existing and existing[0] == token:
                self._mem_locks.pop(key, None)

    def is_locked(self, key: str) -> bool:
        if self._redis is not None:
            try:
                return bool(self._redis.exists(f"lock:{key}"))
            except Exception:
                pass
        now = time.time()
        with self._lock:
            existing = self._mem_locks.get(key)
            return bool(existing and existing[1] > now)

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
