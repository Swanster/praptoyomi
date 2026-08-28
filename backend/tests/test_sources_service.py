import pytest
from app.services.sources import refresh_sources_cache
from app.db.session import get_db


class FakeSuwayomi:
    def __init__(self, data):
        self.data = data

    async def list_sources(self, lang=None, nsfw=None):
        return {"sources": {"nodes": self.data}}


@pytest.mark.asyncio
async def test_refresh_inserts_drops_and_keeps_nsfw_flag(db_path):
    fake = FakeSuwayomi([
        {"id": "100:en", "lang": "en", "displayName": "X EN", "name": "X",
         "iconUrl": "i", "homeUrl": "h", "isNsfw": False, "contentWarning": "SAFE",
         "extension": {"pkgName": "x.y", "name": "X", "versionName": "1", "isInstalled": True}},
        {"id": "200:en", "lang": "en", "displayName": "NSFW", "name": "N",
         "iconUrl": "i", "homeUrl": "h", "isNsfw": True, "contentWarning": "NSFW",
         "extension": {"pkgName": "n", "name": "N", "versionName": "1", "isInstalled": True}},
    ])
    n = await refresh_sources_cache(db_path, fake)
    assert n == 2
    async with get_db() as conn:
        rows = await (await conn.execute("SELECT id, is_nsfw FROM sources ORDER BY id")).fetchall()
    assert rows[0]["id"] == "100:en" and rows[0]["is_nsfw"] == 0
    assert rows[1]["id"] == "200:en" and rows[1]["is_nsfw"] == 1

    fake.data = [fake.data[0]]
    await refresh_sources_cache(db_path, fake)
    async with get_db() as conn:
        ids = {r["id"] for r in await (await conn.execute("SELECT id FROM sources")).fetchall()}
    assert ids == {"100:en"}


@pytest.mark.asyncio
async def test_refresh_ignores_uninstalled_extension_sources(db_path):
    fake = FakeSuwayomi([
        {"id": "1:en", "lang": "en", "displayName": "X", "name": "X",
         "iconUrl": None, "homeUrl": None, "isNsfw": False, "contentWarning": "SAFE",
         "extension": {"pkgName": "x", "name": "X", "versionName": "1", "isInstalled": False}},
    ])
    n = await refresh_sources_cache(db_path, fake)
    assert n == 0
    async with get_db() as conn:
        rows = await (await conn.execute("SELECT id FROM sources")).fetchall()
    assert rows == []
