import copy
import inspect
import os
import threading
import time
from collections import OrderedDict
from functools import wraps
from fastapi import APIRouter

DEFAULT_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "600"))
DEFAULT_MAX_ENTRIES = 256
MISSING = object()

def _freeze(value):
    """Turn lists, sets and dicts into hashable, order-stable tuples."""
    if isinstance(value, set):
        return tuple(sorted((_freeze(v) for v in value), key=repr))
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    if isinstance(value, dict):
        return tuple(sorted((k, _freeze(v)) for k, v in value.items()))
    return value

_KEYABLE_TYPES = (str, int, float, bool, type(None), list, tuple, set, dict)

def make_key(endpoint, params):
    """Build a cache key from the endpoint name and its request parameters."""
    return (endpoint, tuple(sorted(
        (name, _freeze(v)) for name, v in params.items() if isinstance(v, _KEYABLE_TYPES)
    )))
class TTLCache:
    """A small thread-safe in-memory cache whose entries expire after ttl_seconds."""

    def __init__(self, ttl_seconds=DEFAULT_TTL_SECONDS,
                 max_entries=DEFAULT_MAX_ENTRIES, clock=time.monotonic):
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        if max_entries <= 0:
            raise ValueError("max_entries must be positive")
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._clock = clock
        self._entries = OrderedDict()  # key -> (expires_at, value), oldest first
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key):
        """Return a copy of the cached value, or MISSING if absent or expired."""
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                self.misses += 1
                return MISSING
            expires_at, value = entry
            if self._clock() >= expires_at:
                del self._entries[key]
                self.misses += 1
                return MISSING
            self._entries.move_to_end(key)
            self.hits += 1
            return copy.deepcopy(value)

    def set(self, key, value):
        with self._lock:
            self._entries[key] = (self._clock() + self.ttl_seconds, copy.deepcopy(value))
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)

    def clear(self):
        """Remove every entry and reset the hit and miss counters."""
        with self._lock:
            self._entries.clear()
            self.hits = 0
            self.misses = 0

    def stats(self):
        with self._lock:
            return {
                "entries": len(self._entries),
                "hits": self.hits,
                "misses": self.misses,
                "ttl_seconds": self.ttl_seconds,
            }

cache = TTLCache()

def cached(endpoint):
    def decorator(func):
        if inspect.iscoroutinefunction(func):
            @wraps(func)
            async def async_wrapper(*args, **kwargs):
                key = make_key(endpoint, kwargs)
                value = cache.get(key)
                if value is not MISSING:
                    return value
                result = await func(*args, **kwargs)
                cache.set(key, result)
                return result
            return async_wrapper

        @wraps(func)
        def wrapper(*args, **kwargs):
            key = make_key(endpoint, kwargs)
            value = cache.get(key)
            if value is not MISSING:
                return value
            result = func(*args, **kwargs)
            cache.set(key, result)
            return result
        return wrapper
    return decorator


router = APIRouter(prefix="/cache", tags=["cache"])


@router.get("/stats")
def cache_stats():
    """How many entries are cached and how often requests hit or miss."""
    return cache.stats()


@router.post("/clear")
def cache_clear():
    """Empty the cache, for example after reloading the data."""
    cache.clear()
    return {"cleared": True}
