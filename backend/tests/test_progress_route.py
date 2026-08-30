from __future__ import annotations
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from app.main import app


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
async def test_continue_reading_returns_empty_list(_settings):
    ac = _settings
    r = await ac.get("/api/progress/continue")
    assert r.status_code == 200
    assert r.json() == []

@pytest.mark.asyncio
async def test_post_progress_creates_entry(_settings):
    ac = _settings
    r = await ac.post("/api/progress", json={
        "source_id": "s1", "manga_id": 1, "chapter_id": 9,
        "page": 0, "total": 10,
    })
    assert r.status_code == 200
