from __future__ import annotations
import httpx
from fastapi import Depends

from app.config import settings
from app.services.suwayomi import SuwayomiClient
from app.services.cache import TTLCacheWrapper


_http: httpx.AsyncClient | None = None
_cache: TTLCacheWrapper | None = None


async def startup() -> None:
    global _http, _cache
    _http = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0))
    _cache = TTLCacheWrapper()


async def shutdown() -> None:
    global _http
    if _http:
        await _http.aclose()
        _http = None


def http_dep() -> httpx.AsyncClient:
    assert _http is not None
    return _http


def cache_dep() -> TTLCacheWrapper:
    assert _cache is not None
    return _cache


def suwayomi_dep(http: httpx.AsyncClient = Depends(http_dep)) -> SuwayomiClient:
    return SuwayomiClient(settings.suwayomi_api_url, http)
