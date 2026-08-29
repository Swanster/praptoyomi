from __future__ import annotations
import httpx
from fastapi import Depends

from app import config
from app.services.suwayomi import SuwayomiClient
from app.services.cache import TTLCacheWrapper


_http: httpx.AsyncClient | None = None
_cache: TTLCacheWrapper | None = None


async def startup() -> None:
    global _http, _cache
    _http = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0))
    _cache = TTLCacheWrapper()
    # Best-effort: register the keiyoushi extension store on Suwayomi and
    # pull its extension list so the Browse -> Install path is hot on
    # first click. A failure here is non-fatal — the next
    # POST /api/catalog/sync retries registration, and the user can
    # install from Browse once it succeeds.
    import logging
    from app.config import settings
    suw = SuwayomiClient(settings.suwayomi_api_url, _http)
    try:
        await suw.add_extension_store(
            "https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.json"
        )
        await suw.fetch_extensions()
    except Exception as e:
        logging.getLogger(__name__).warning("startup: extension store init failed: %s", e)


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
    return SuwayomiClient(config.settings.suwayomi_api_url, http)
