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


@pytest.mark.asyncio
@respx.mock
async def test_pages_rewrite_to_app_owned_paths_and_never_expose_suwayomi_paths():
    respx.post(SUW).mock(return_value=Response(200, json={"data": {"fetchChapterPages": {
        "pages": [
            "/api/v1/manga/1/chapter/2/page/0?referer=komiku",
            "/api/v1/manga/1/chapter/2/page/1?referer=komiku",
        ],
        "chapter": {"id": 9, "mangaId": 1, "sourceId": "a:en", "pageCount": 2},
    }}}))
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            unauth = await ac.get("/api/chapter/9/pages")
            assert unauth.status_code == 401
            await ac.post("/api/auth/register", json={"username": "ch_pages_u", "password": "password123"})
            r = await ac.get("/api/chapter/9/pages")
            assert r.status_code == 200
            j = r.json()
        # Every URL is app-owned, never Suwayomi.
        assert j["page_count"] == 2
        assert j["pages"] == ["/api/chapter/9/page/0", "/api/chapter/9/page/1"]
        for p in j["pages"]:
            assert not p.startswith("/api/v1/")
            assert not p.startswith("http://")
        # Originals are stored for the streaming endpoint.
        assert _paths[(9, 0)] == "/api/v1/manga/1/chapter/2/page/0?referer=komiku"
    finally:
        clear_chapter_cache(9)
