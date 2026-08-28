from __future__ import annotations
import json
import time


class TTLCacheWrapper:
    def __init__(self, maxsize: int = 512):
        self._store: dict[str, tuple[float, object]] = {}
        self._maxsize = maxsize

    def make_key(self, prefix: str, params: dict | None = None) -> str:
        if not params:
            return prefix
        normalized = {k: params[k] for k in sorted(params)}
        body = json.dumps(normalized, separators=(",", ":"), default=str)
        return f"{prefix}?{body}"

    def get(self, key: str):
        item = self._store.get(key)
        if not item:
            return None
        expires_at, value = item
        if expires_at < time.time():
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value, ttl_seconds: int) -> None:
        if len(self._store) >= self._maxsize:
            self._store.pop(next(iter(self._store)), None)
        self._store[key] = (time.time() + ttl_seconds, value)

    def invalidate_prefix(self, prefix: str) -> int:
        n = 0
        for k in list(self._store.keys()):
            if k.startswith(prefix):
                self._store.pop(k, None)
                n += 1
        return n
