from __future__ import annotations
import httpx
from fastapi import Depends, Request

from app.db.session import get_db
from app.errors import APIError

from app import config
from app.services.ratelimit import SlidingWindowLimiter
from app.services.suwayomi import SuwayomiClient
from app.services.cache import TTLCacheWrapper


_http: httpx.AsyncClient | None = None
_cache: TTLCacheWrapper | None = None
_login_limiter: SlidingWindowLimiter | None = None
_register_limiter: SlidingWindowLimiter | None = None


async def startup() -> None:
    global _http, _cache, _login_limiter, _register_limiter
    _http = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0))
    _cache = TTLCacheWrapper()
    _login_limiter = SlidingWindowLimiter(max_requests=10, window_seconds=60)
    _register_limiter = SlidingWindowLimiter(max_requests=10, window_seconds=60)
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
    global _http, _login_limiter, _register_limiter
    if _http:
        await _http.aclose()
        _http = None
    _login_limiter = None
    _register_limiter = None


def http_dep() -> httpx.AsyncClient:
    assert _http is not None
    return _http


def cache_dep() -> TTLCacheWrapper:
    assert _cache is not None
    return _cache


def login_limiter_dep() -> SlidingWindowLimiter:
    global _login_limiter
    if _login_limiter is None:
        _login_limiter = SlidingWindowLimiter(max_requests=10, window_seconds=60)
    return _login_limiter


def register_limiter_dep() -> SlidingWindowLimiter:
    global _register_limiter
    if _register_limiter is None:
        _register_limiter = SlidingWindowLimiter(max_requests=10, window_seconds=60)
    return _register_limiter


def suwayomi_dep(http: httpx.AsyncClient = Depends(http_dep)) -> SuwayomiClient:
    return SuwayomiClient(config.settings.suwayomi_api_url, http)


async def get_optional_user(request: Request) -> dict | None:
    """Resolve the logged-in user from the session_token cookie, or None."""
    token = request.cookies.get("session_token")
    if not token:
        return None
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT s.user_id AS id, u.username AS username, u.is_admin AS is_admin, u.created_at AS created_at "
            "FROM sessions s JOIN users u ON s.user_id = u.id "
            "WHERE s.token = ? AND datetime(s.expires_at) > datetime('now')",
            (token,),
        )
        row = await cur.fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "username": row["username"],
        "is_admin": bool(row["is_admin"]),
        "created_at": row["created_at"],
    }


async def get_current_user(user: dict | None = Depends(get_optional_user)) -> dict:
    """Require a logged-in user from the session_token cookie."""
    if user is None:
        raise APIError("not_authenticated", "Not authenticated", status_code=401)
    return user


async def get_current_admin(current_user: dict = Depends(get_current_user)) -> dict:
    """Require an authenticated admin user."""
    if not current_user.get("is_admin"):
        raise APIError("forbidden", "Admin privileges required", status_code=403)
    return current_user
