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
        unauth = await ac.get("/api/manga/1")
        assert unauth.status_code == 401
        await ac.post("/api/auth/register", json={"username": "manga_u", "password": "password123"})
        r = await ac.get("/api/manga/1")
        assert r.status_code == 200
    body = route.calls.last.request.content.decode()
    assert "fetchMangaAndChapters" in body
    assert "fetchManga: true" in body
    assert "fetchChapters: true" in body
    assert "chapters(first:" not in body


@pytest.mark.asyncio
@respx.mock
async def test_get_manga_overlays_per_user_reading_progress():
    respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"fetchMangaAndChapters": {
            "manga": {"id": 1, "title": "Overgeared", "sourceId": "a:en", "inLibrary": False},
            "chapters": [
                {"id": 9, "name": "Ch. 1", "chapterNumber": 1, "pageCount": 10,
                 "uploadDate": "1732636800000", "lastPageRead": 7, "url": "u1", "sourceOrder": 1},
                {"id": 10, "name": "Ch. 2", "chapterNumber": 2, "pageCount": 12,
                 "uploadDate": "1732723200000", "lastPageRead": 7, "url": "u2", "sourceOrder": 2},
            ],
        }}
    }))
    from app.services.progress import upsert_progress

    user_a = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    user_b = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    try:
        await user_a.post("/api/auth/register", json={"username": "alice", "password": "password123"})
        inv = (await user_a.post("/api/auth/invites", json={"max_uses": 1, "expires_in_hours": 24})).json()
        await user_b.post(
            "/api/auth/register",
            json={"username": "bob", "password": "password123", "invite_code": inv["code"]},
        )
        me_a = (await user_a.get("/api/auth/me")).json()
        await upsert_progress("a:en", 1, 9, last_page=10, total_pages=10, user_id=me_a["id"])
        await upsert_progress("a:en", 1, 10, last_page=3, total_pages=12, user_id=me_a["id"])

        ra = await user_a.get("/api/manga/1")
        assert ra.status_code == 200
        chs_a = ra.json()["fetchMangaAndChapters"]["chapters"]
        assert chs_a[0]["isRead"] is True
        assert chs_a[0]["lastPageRead"] == 10
        assert chs_a[0]["uploadDate"] == "1732636800000"
        assert chs_a[1]["isRead"] is False
        assert chs_a[1]["lastPageRead"] == 3

        rb = await user_b.get("/api/manga/1")
        assert rb.status_code == 200
        chs_b = rb.json()["fetchMangaAndChapters"]["chapters"]
        assert chs_b[0]["isRead"] is False
        assert chs_b[0]["lastPageRead"] == 0
        assert chs_b[1]["isRead"] is False
        assert chs_b[1]["lastPageRead"] == 0

        # Per-user inLibrary isolation: Alice adds manga 1, Bob still sees False.
        from app.services.library import add_to_library
        class _FakeSuw:
            async def set_in_library(self, manga_id, in_library):
                return {"updateManga": {"manga": {"id": manga_id, "inLibrary": in_library}}}
        await add_to_library("a:en", 1, _FakeSuw(), user_id=me_a["id"])
        ra2 = await user_a.get("/api/manga/1")
        rb2 = await user_b.get("/api/manga/1")
        assert ra2.json()["fetchMangaAndChapters"]["manga"]["inLibrary"] is True
        assert rb2.json()["fetchMangaAndChapters"]["manga"]["inLibrary"] is False
    finally:
        await user_a.aclose()
        await user_b.aclose()
