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

from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.mark.asyncio
async def test_set_get_setting():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.put("/api/settings/theme", json={"value": "dark"})
        assert r.status_code == 200
        r = await ac.get("/api/settings/theme")
        assert r.json()["value"] == "dark"
