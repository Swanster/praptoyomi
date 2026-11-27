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


from contextlib import asynccontextmanager


@asynccontextmanager
async def _authed_client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await ac.post("/api/auth/register", json={"username": "ext_tester", "password": "test1234"})
        await ac.post("/api/auth/login", json={"username": "ext_tester", "password": "test1234"})
        yield ac


@pytest.mark.asyncio
@respx.mock
async def test_install_sends_updateExtension_install_true():
    route = respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"updateExtension": {"extension": {"pkgName": "x.y", "isInstalled": True, "hasUpdate": False}}}
    }))
    async with _authed_client() as ac:
        r = await ac.post("/api/extensions/x.y/install")
        assert r.status_code == 200
    body = route.calls[0].request.content.decode()
    assert "x.y" in body and "install: true" in body


@pytest.mark.asyncio
@respx.mock
async def test_uninstall_sends_uninstall_true():
    route = respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"updateExtension": {"extension": {"pkgName": "x.y", "isInstalled": False, "hasUpdate": False}}}
    }))
    async with _authed_client() as ac:
        r = await ac.post("/api/extensions/x.y/uninstall")
        assert r.status_code == 200
    body = route.calls[0].request.content.decode()
    assert "uninstall: true" in body


@pytest.mark.asyncio
async def test_extensions_require_auth():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r1 = await ac.post("/api/extensions/x.y/install")
        r2 = await ac.post("/api/extensions/x.y/uninstall")
        assert r1.status_code == 401
        assert r2.status_code == 401


@pytest.mark.asyncio
async def test_extensions_require_admin():
    async with _authed_client() as admin:
        # First registered user is admin
        assert (await admin.get("/api/auth/me")).json()["is_admin"] is True
        inv = (await admin.post("/api/auth/invites", json={"max_uses": 1, "expires_in_hours": 24})).json()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as friend:
        reg = await friend.post(
            "/api/auth/register",
            json={"username": "friend_user", "password": "test1234", "invite_code": inv["code"]},
        )
        assert reg.status_code == 200
        assert (await friend.get("/api/auth/me")).json()["is_admin"] is False
        r1 = await friend.post("/api/extensions/x.y/install")
        r2 = await friend.post("/api/extensions/x.y/uninstall")
        assert r1.status_code == 403
        assert r2.status_code == 403


@pytest.mark.asyncio
@respx.mock
async def test_extensions_reject_invalid_package_name():
    route = respx.post(SUW).mock(return_value=Response(200, json={"data": {}}))
    async with _authed_client() as ac:
        r = await ac.post('/api/extensions/x",patch:{install:true}}/install')
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "invalid_package_name"
    assert len(route.calls) == 0


@pytest.mark.asyncio
async def test_no_toggle_route():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.patch("/api/extensions/x.y/toggle")
        assert r.status_code == 405
