from __future__ import annotations
import pytest
from httpx import AsyncClient, ASGITransport

from app.main import app


@pytest.mark.asyncio
async def test_settings_put_and_get_valid_key(db_path):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        login = await ac.post("/api/auth/login", json={"username": "test", "password": "test1234"})
        assert login.status_code == 200
        put_resp = await ac.put("/api/settings/theme", json={"value": "dark"})
        assert put_resp.status_code == 200
        get_resp = await ac.get("/api/settings/theme")
        assert get_resp.status_code == 200
        assert get_resp.json() == {"key": "theme", "value": "dark"}


@pytest.mark.asyncio
async def test_settings_put_unknown_key_returns_400(db_path):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await ac.post("/api/auth/login", json={"username": "test", "password": "test1234"})
        resp = await ac.put("/api/settings/unknown_key", json={"value": "x"})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "invalid_setting"


@pytest.mark.asyncio
async def test_settings_put_oversized_value_returns_422(db_path):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await ac.post("/api/auth/login", json={"username": "test", "password": "test1234"})
        resp = await ac.put("/api/settings/theme", json={"value": "x" * 300})
    assert resp.status_code == 422
