import pytest
from app.db.session import get_db


@pytest.mark.asyncio
async def test_get_db_creates_tables(db_path):
    async with get_db() as conn:
        cur = await conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = [r[0] for r in await cur.fetchall()]
    for t in ("keiyoushi_extensions", "keiyoushi_sources", "sources", "library_manga",
              "reading_progress", "app_settings"):
        assert t in tables


@pytest.mark.asyncio
async def test_get_db_applies_wal(db_path):
    async with get_db() as conn:
        cur = await conn.execute("PRAGMA journal_mode")
        mode = (await cur.fetchone())[0]
    assert mode.lower() == "wal"
