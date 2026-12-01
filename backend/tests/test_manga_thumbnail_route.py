"""The frontend receives `thumbnailUrl: /api/v1/manga/{id}/thumbnail` from
the backend and renders <img src>. Without a backend route, every cover
is a 404. This test verifies the route proxies Suwayomi's response
(status, body, content-type, cache-control) verbatim.
"""
import os
import pytest
import pytest_asyncio
import respx
from httpx import AsyncClient, ASGITransport, Response

os.environ.setdefault("KOMIK_DB_PATH", ":memory:")
os.environ.setdefault("SUWAYOMI_API_URL", "http://suwayomi:4567/api/graphql")
os.environ.setdefault("SUWAYOMI_PAGE_BASE_URL", "http://suwayomi:4567")

import app.config as cfg  # noqa: E402
from app.config import Settings  # noqa: E402


@pytest_asyncio.fixture
async def _settings(monkeypatch, tmp_path):
    db = tmp_path / "test.db"
    monkeypatch.setenv("KOMIK_DB_PATH", str(db))
    cfg.settings = Settings()
    from app import deps
    deps._http = None
    deps._cache = None
    from app.db.session import init_db
    from app.deps import startup
    await init_db()
    await startup()
    try:
        yield
    finally:
        from app import deps as _deps
        await _deps.shutdown()


@pytest.mark.asyncio
@respx.mock
async def test_thumbnail_proxies_binary_and_cache_control(_settings):
    body = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    suw = respx.get("http://suwayomi:4567/api/v1/manga/23/thumbnail").mock(
        return_value=Response(
            200,
            content=body,
            headers={"content-type": "image/png", "cache-control": "max-age=86400"},
        )
    )
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        unauth = await ac.get("/api/v1/manga/23/thumbnail")
        assert unauth.status_code == 401
        await ac.post("/api/auth/register", json={"username": "thumb_u1", "password": "password123"})
        r = await ac.get("/api/v1/manga/23/thumbnail")
    assert r.status_code == 200
    assert r.content == body
    assert r.headers["content-type"] == "image/png"
    assert r.headers["cache-control"] == "private, max-age=86400"
    assert suw.called


@pytest.mark.asyncio
@respx.mock
async def test_thumbnail_passes_through_upstream_status(_settings):
    # When Suwayomi returns 404 (e.g. manga not yet cached), the route
    # must propagate that — the frontend will fall back to the placeholder.
    respx.get("http://suwayomi:4567/api/v1/manga/9999/thumbnail").mock(
        return_value=Response(404, content=b"not found", headers={"content-type": "text/plain"})
    )
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await ac.post("/api/auth/register", json={"username": "thumb_u2", "password": "password123"})
        r = await ac.get("/api/v1/manga/9999/thumbnail")
    assert r.status_code == 404
    assert r.content == b""
    assert r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.asyncio
@respx.mock
async def test_thumbnail_sets_nosniff_and_strips_mime_params(_settings):
    body = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
    respx.get("http://suwayomi:4567/api/v1/manga/24/thumbnail").mock(
        return_value=Response(
            200,
            content=body,
            headers={"content-type": "image/png; charset=binary"},
        )
    )
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await ac.post("/api/auth/register", json={"username": "thumb_u3", "password": "password123"})
        r = await ac.get("/api/v1/manga/24/thumbnail")
    assert r.status_code == 200
    assert r.content == body
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-type"].startswith("image/png")


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("bad_mime", ["image/svg+xml", "text/html; charset=utf-8"])
async def test_thumbnail_rejects_svg_and_html(_settings, bad_mime):
    respx.get("http://suwayomi:4567/api/v1/manga/25/thumbnail").mock(
        return_value=Response(
            200,
            content=b"<svg><script>alert(1)</script></svg>",
            headers={"content-type": bad_mime},
        )
    )
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await ac.post("/api/auth/register", json={"username": "thumb_u4", "password": "password123"})
        r = await ac.get("/api/v1/manga/25/thumbnail")
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "upstream_error"


@pytest.mark.asyncio
@respx.mock
async def test_thumbnail_rejects_oversize_content_length(_settings):
    respx.get("http://suwayomi:4567/api/v1/manga/26/thumbnail").mock(
        return_value=Response(
            200,
            content=b"",
            headers={"content-type": "image/jpeg", "content-length": str(60 * 1024 * 1024)},
        )
    )
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await ac.post("/api/auth/register", json={"username": "thumb_u5", "password": "password123"})
        r = await ac.get("/api/v1/manga/26/thumbnail")
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "upstream_error"


@pytest.mark.asyncio
@respx.mock
async def test_thumbnail_rejects_redirect(_settings):
    respx.get("http://suwayomi:4567/api/v1/manga/27/thumbnail").mock(
        return_value=Response(302, headers={"location": "http://169.254.169.254/latest"})
    )
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await ac.post("/api/auth/register", json={"username": "thumb_u6", "password": "password123"})
        r = await ac.get("/api/v1/manga/27/thumbnail")
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "upstream_error"


@pytest.mark.asyncio
@respx.mock
async def test_thumbnail_aborts_chunked_stream_over_max_bytes(_settings, monkeypatch):
    import app.routers.manga_thumbnail as thumb_router
    from app.errors import APIError

    async def _chunked():
        yield b"012345"
        yield b"6789ABCDEF"

    monkeypatch.setattr(thumb_router, "MAX_THUMBNAIL_BYTES", 10)
    respx.get("http://suwayomi:4567/api/v1/manga/28/thumbnail").mock(
        return_value=Response(200, stream=_chunked(), headers={"content-type": "image/jpeg"})
    )
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await ac.post("/api/auth/register", json={"username": "thumb_u7", "password": "password123"})
        with pytest.raises(RuntimeError) as exc:
            await ac.get("/api/v1/manga/28/thumbnail")
    assert isinstance(exc.value.__cause__, APIError)
