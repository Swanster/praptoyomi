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
from app.db.session import get_db

SUW = "http://suwayomi:4567/api/graphql"


@pytest.mark.asyncio
@respx.mock
async def test_add_calls_updateManga_inLibrary_true():
    route = respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"updateManga": {"manga": {"id": 1, "inLibrary": True}}}
    }))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.post("/api/library/a:en/1")
        assert r.status_code == 201
    body = route.calls.last.request.content.decode()
    assert "updateManga" in body
    assert "inLibrary: true" in body
    assert "updateMangaCategories" not in body
    async with get_db() as conn:
        row = (await (await conn.execute("SELECT * FROM library_manga WHERE source_id='a:en' AND manga_id=1")).fetchone())
    assert row is not None


@pytest.mark.asyncio
@respx.mock
async def test_remove_calls_updateManga_inLibrary_false():
    route = respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"updateManga": {"manga": {"id": 1, "inLibrary": False}}}
    }))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await ac.post("/api/library/a:en/1")
        r = await ac.delete("/api/library/a:en/1")
        assert r.status_code == 200
    body = route.calls.last.request.content.decode()
    assert "inLibrary: false" in body
    async with get_db() as conn:
        row = (await (await conn.execute("SELECT * FROM library_manga WHERE source_id='a:en' AND manga_id=1")).fetchone())
    assert row is None


@pytest.mark.asyncio
@respx.mock
async def test_get_library_returns_enriched_shape():
    respx.post(SUW).mock(return_value=Response(200, json={
        "data": {
            "updateManga": {"manga": {"id": 1, "inLibrary": True}},
            "fetchMangaAndChapters": {"manga": {
                "id": 1, "title": "Solo Leveling", "thumbnailUrl": "/t/1",
                "sourceId": "a:en",
            }},
        }
    }))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await ac.post("/api/library/a:en/1")
        r = await ac.get("/api/library")
        assert r.status_code == 200
        rows = r.json()
    assert len(rows) == 1
    assert rows[0]["source_id"] == "a:en"
    assert rows[0]["manga_id"] == 1
    assert rows[0]["title"] == "Solo Leveling"
    assert rows[0]["thumbnailUrl"] == "/t/1"
