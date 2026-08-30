from __future__ import annotations
import os
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from app.main import app

os.environ.setdefault("KOMIK_DB_PATH", ":memory:")
os.environ.setdefault("SUWAYOMI_API_URL", "http://suwayomi:4567/api/graphql")
os.environ.setdefault("SUWAYOMI_PAGE_BASE_URL", "http://suwayomi:4567")

@pytest_asyncio.fixture(autouse=True)
async def _settings():
    from app.config import Settings
    import app.config as cfg
    cfg.settings = Settings()
    from app.db.session import init_db, shutdown
    await init_db()
    # Single client for register, login, and all test requests — cookie jar holds session_token
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    await ac.post("/api/register", json={"username": "test", "password": "test1234"})
    await ac.post("/api/login", json={"username": "test", "password": "test1234"})
    try:
        yield ac
    finally:
        await ac.aclose()
        await shutdown()
