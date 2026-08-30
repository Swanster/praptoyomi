from __future__ import annotations
import pytest
import pytest_asyncio
import respx
from httpx import AsyncClient, ASGITransport, Response
from app.main import app

SUW = "http://suwayomi:4567/api/graphql"


@pytest_asyncio.fixture
async def _settings(db_path):
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    await ac.post("/api/auth/register", json={"username": "test", "password": "test1234"})
    await ac.post("/api/auth/login", json={"username": "test", "password": "test1234"})
    try:
        yield ac
    finally:
        await ac.aclose()


@pytest.mark.asyncio
async def test_get_library_returns_empty_list(_settings):
    ac = _settings
    r = await ac.get("/api/library")
    assert r.status_code == 200
    assert r.json() == []

@pytest.mark.asyncio
@respx.mock
async def test_add_calls_updateManga_inLibrary_true(_settings):
    respx.post(SUW).mock(return_value=Response(200, json={"data": {"updateManga": {"manga": {"id": 1, "inLibrary": True}}}}))
    ac = _settings
    r = await ac.post("/api/library/s1/1", json={})
    assert r.status_code == 201
    assert r.json()["ok"] is True
    assert b"inLibrary: true" in respx.calls.last.request.content

@pytest.mark.asyncio
@respx.mock
async def test_remove_calls_removeManga_inLibrary_false(_settings):
    respx.post(SUW).mock(return_value=Response(200, json={"data": {"updateManga": {"manga": {"id": 1, "inLibrary": False}}}}))
    ac = _settings
    await ac.post("/api/library/s1/1", json={})
    r = await ac.delete("/api/library/s1/1")
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert b"inLibrary: false" in respx.calls.last.request.content
