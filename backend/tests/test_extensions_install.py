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
async def test_install_sends_updateExtension_install_true():
    route = respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"updateExtension": {"extension": {"pkgName": "x.y", "isInstalled": True, "hasUpdate": False}}}
    }))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.post("/api/extensions/x.y/install")
    body = route.calls[0].request.content.decode()

    # JSON body escapes inner quotes around pkgName; the raw `x.y` value
    # survives encoding intact, so verify it that way (mirrors the pattern
    # used in tests/test_suwayomi_client.py::test_install_extension_uses_pkgname).
    assert "x.y" in body and "install: true" in body


@pytest.mark.asyncio
@respx.mock
async def test_uninstall_sends_uninstall_true():
    route = respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"updateExtension": {"extension": {"pkgName": "x.y", "isInstalled": False, "hasUpdate": False}}}
    }))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.post("/api/extensions/x.y/uninstall")
        assert r.status_code == 200
    body = route.calls[0].request.content.decode()
    assert "uninstall: true" in body


@pytest.mark.asyncio
async def test_no_toggle_route():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.patch("/api/extensions/x.y/toggle")
        assert r.status_code == 405
