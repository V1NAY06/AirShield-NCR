from __future__ import annotations

import threading
import time
from typing import Any, Callable, TypeVar

from app.core.config import get_cache_ttl

T = TypeVar("T")

_LOCK = threading.Lock()
_STORE: dict[str, tuple[float, Any]] = {}


def cached_call(
    key: str,
    fetcher: Callable[[], T],
    *,
    ttl_seconds: int | None = None,
    force_refresh: bool = False,
) -> tuple[T, bool]:
    """
    Execute `fetcher` with an in-memory TTL cache.
    Returns (value, cache_hit).
    """
    ttl = get_cache_ttl() if ttl_seconds is None else ttl_seconds
    now = time.monotonic()

    if not force_refresh:
        with _LOCK:
            entry = _STORE.get(key)
            if entry is not None:
                expires_at, payload = entry
                if now < expires_at:
                    return payload, True

    value = fetcher()
    with _LOCK:
        _STORE[key] = (time.monotonic() + ttl, value)
    return value, False


def clear_cache() -> int:
    with _LOCK:
        count = len(_STORE)
        _STORE.clear()
        return count
