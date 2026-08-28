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

SUW = "http://suwayomi:4567/api/graphql"


@pytest.mark.asyncio
@respx.mock
async def test_get_manga_uses_fetchMangaAndChapters_with_required_bools():
    route = respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"fetchMangaAndChapters": {
            "manga": {"id": 1, "title": "X", "sourceId": "a:en", "inLibrary": False},
            "chapters": [{"id": 9, "name": "ch1", "chapterNumber": 1, "pageCount": 10,
                          "url": "u", "sourceOrder": 1}],
        }}
    }))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.get("/api/manga/1")
        assert r.status_code == 200
    body = route.calls.last.request.content.decode()
    assert "fetchMangaAndChapters" in body
    assert "fetchManga: true" in body
    assert "fetchChapters: true" in body
    assert "chapters(first:" not in body
