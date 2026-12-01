from __future__ import annotations
from collections import OrderedDict, deque
import math
import time
from typing import Callable

from fastapi import Request


class SlidingWindowLimiter:
    """In-memory bounded sliding-window rate limiter keyed by client identifier."""

    def __init__(
        self,
        max_requests: int,
        window_seconds: int,
        max_keys: int = 4096,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._clock = clock
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()

    def check(self, key: str) -> tuple[bool, int]:
        now = self._clock()
        cutoff = now - self.window_seconds
        q = self._hits.get(key)
        if q is None:
            if len(self._hits) >= self.max_keys:
                self._hits.popitem(last=False)
            q = deque()
            self._hits[key] = q
        else:
            self._hits.move_to_end(key)

        while q and q[0] <= cutoff:
            q.popleft()

        if len(q) >= self.max_requests:
            retry_after = max(1, math.ceil(q[0] + self.window_seconds - now))
            return False, retry_after

        q.append(now)
        return True, 0


def get_client_ip(request: Request, trust_proxy_headers: bool) -> str:
    """Resolve caller IP, trusting proxy headers only when explicitly enabled.

    When enabled, assumes Cloudflare (which overwrites ``CF-Connecting-IP``) or a
    trusted reverse proxy appending the peer address to ``X-Forwarded-For``.
    """
    if trust_proxy_headers:
        cf_ip = (request.headers.get("cf-connecting-ip") or "").strip()
        if cf_ip:
            return cf_ip
        xff_parts = [p.strip() for p in (request.headers.get("x-forwarded-for") or "").split(",") if p.strip()]
        if xff_parts:
            return xff_parts[-1]
    return request.client.host if getattr(request, "client", None) else "unknown"
