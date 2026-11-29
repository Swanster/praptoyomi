import os
import pytest
import pytest_asyncio
from app.config import Settings
import app.config as cfg
os.environ.setdefault("KOMIK_DB_PATH", ":memory:")
os.environ.setdefault("SUWAYOMI_API_URL", "http://suwayomi:4567/api/graphql")
os.environ.setdefault("SUWAYOMI_PAGE_BASE_URL", "http://suwayomi:4567")

@pytest_asyncio.fixture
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
async def test_list_sources_filters_nsfw_off_in_python(_settings):
    respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"sources": {"nodes": [
            {"id": "a:en", "displayName": "A", "name": "A", "lang": "en",
             "iconUrl": "i", "homeUrl": "h", "isNsfw": False, "contentWarning": "SAFE",
             "extension": {"pkgName": "x", "name": "X", "versionName": "1", "isInstalled": True}},
            {"id": "b:en", "displayName": "B", "name": "B", "lang": "en",
             "iconUrl": "i", "homeUrl": "h", "isNsfw": True, "contentWarning": "NSFW",
             "extension": {"pkgName": "y", "name": "Y", "versionName": "1", "isInstalled": True}},
        ]}}
    }))
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    await ac.post("/api/auth/register", json={"username": "test", "password": "test1234"})
    await ac.post("/api/auth/login", json={"username": "test", "password": "test1234"})
    r = await ac.get("/api/sources?nsfw=0")
    assert r.status_code == 200
    assert [n["id"] for n in r.json()["sources"]["nodes"]] == ["a:en"]
    await ac.aclose()
    body = respx.calls.last.request.content.decode()
    assert "filter:" not in body
