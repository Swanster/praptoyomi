import os
import pytest
import pytest_asyncio
from app.config import Settings
import app.config as cfg
os.environ.setdefault("KOMIK_DB_PATH", ":memory:")
os.environ.setdefault("SUWAYOMI_API_URL", "http://suwayomi:4567/api/graphql")
os.environ.setdefault("SUWAYOMI_PAGE_BASE_URL", "http://suwayomi:4567")

@pytest_asyncio.fixture(autouse=True)
async def _settings(monkeypatch, tmp_path):
    db = tmp_path / "test.db"
    monkeypatch.setenv("KOMIK_DB_PATH", str(db))
    cfg.settings = Settings()
    from app.db.session import init_db
    from app.deps import startup, shutdown
    await init_db()
    await startup()
    try:
        yield
    finally:
        await shutdown()

import respx
from httpx import AsyncClient, ASGITransport, Response
from app.main import app
from app.services.pages import _paths, clear_chapter_cache

SUW = "http://suwayomi:4567/api/graphql"
PAGE_BASE = "http://suwayomi:4567"


@pytest.mark.asyncio
@respx.mock
async def test_page_stream_proxies_to_suwayomi_and_returns_bytes():
    _paths[(9, 0)] = "/api/v1/manga/1/chapter/2/page/0?referer=komiku"
    _paths[(9, 1)] = "/api/v1/manga/1/chapter/2/page/1?referer=komiku"
    respx.get(f"{PAGE_BASE}/api/v1/manga/1/chapter/2/page/0").mock(return_value=Response(
        200, content=b"\xff\xd8FAKE", headers={"content-type": "image/jpeg"}))
    respx.get(f"{PAGE_BASE}/api/v1/manga/1/chapter/2/page/1").mock(return_value=Response(
        200, content=b"\xff\xd8FAKE2", headers={"content-type": "image/jpeg"}))
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            unauth = await ac.get("/api/chapter/9/page/0")
            assert unauth.status_code == 401
            await ac.post("/api/auth/register", json={"username": "ch_stream_u", "password": "password123"})
            r = await ac.get("/api/chapter/9/page/0")
            assert r.status_code == 200
            assert r.content == b"\xff\xd8FAKE"
            assert r.headers["cache-control"] == "private, max-age=86400, immutable"
            assert r.headers["x-content-type-options"] == "nosniff"
    finally:
        clear_chapter_cache(9)
