"""Cache layer with Redis primary + in-memory fallback.

If REDIS_URL is empty (zero-infra dev mode), all calls fall back to a per-process
TTL dict — fine for development, transparently swaps to Redis in production.
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from app.core.config import get_settings

T = TypeVar("T")
_redis: Any | None = None
_redis_failed: bool = False
_inproc: dict[str, tuple[float, str]] = {}
_inproc_lock = asyncio.Lock()


def _try_get_redis() -> Any | None:
    global _redis, _redis_failed
    if _redis is not None or _redis_failed:
        return _redis
    s = get_settings()
    if not s.redis_enabled:
        _redis_failed = True
        return None
    try:
        import redis.asyncio as redis  # noqa: PLC0415
        _redis = redis.from_url(
            s.redis_url, encoding="utf-8", decode_responses=True, health_check_interval=30
        )
        return _redis
    except Exception:  # noqa: BLE001
        _redis_failed = True
        return None


def get_redis() -> Any | None:
    return _try_get_redis()


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        try:
            await _redis.aclose()
        except Exception:  # noqa: BLE001
            pass
    _redis = None


async def cache_get(key: str) -> str | None:
    r = _try_get_redis()
    if r is not None:
        try:
            return await r.get(key)
        except Exception:  # noqa: BLE001
            pass
    async with _inproc_lock:
        item = _inproc.get(key)
        if item is None:
            return None
        expires_at, value = item
        if expires_at < time.time():
            _inproc.pop(key, None)
            return None
        return value


async def cache_set(key: str, value: str, ttl: int) -> None:
    r = _try_get_redis()
    if r is not None:
        try:
            await r.set(key, value, ex=ttl)
            return
        except Exception:  # noqa: BLE001
            pass
    async with _inproc_lock:
        _inproc[key] = (time.time() + ttl, value)


async def cache_aside(
    key: str,
    ttl: int,
    loader: Callable[[], Awaitable[T]],
) -> T:
    cached = await cache_get(key)
    if cached is not None:
        return json.loads(cached)
    value = await loader()
    await cache_set(key, json.dumps(value, default=str), ttl)
    return value
