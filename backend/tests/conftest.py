from __future__ import annotations
import os
import pytest_asyncio

os.environ.setdefault("KOMIK_DB_PATH", ":memory:")

from app.db.session import init_db  # noqa: E402


@pytest_asyncio.fixture
async def db_path(tmp_path):
    path = tmp_path / "test.db"
    os.environ["KOMIK_DB_PATH"] = str(path)
    from app.config import Settings
    import app.config as cfg
    cfg.settings = Settings()
    await init_db()
    yield str(path)
