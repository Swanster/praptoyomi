from __future__ import annotations
import os
import pytest_asyncio

os.environ.setdefault("KOMIK_DB_PATH", ":memory:")
os.environ.setdefault("KOMIK_REQUIRE_INVITE", "false")

from app.db.session import init_db, get_db  # noqa: E402
from app.deps import startup, shutdown  # noqa: E402
import bcrypt  # noqa: E402


@pytest_asyncio.fixture
async def db_path(tmp_path):
    path = tmp_path / "test.db"
    os.environ["KOMIK_DB_PATH"] = str(path)
    from app.config import Settings
    import app.config as cfg
    cfg.settings = Settings()
    await init_db()
    # Same cache/http init the app lifespan runs, so route tests that hit
    # cache_dep/suwayomi_dep get a populated _cache without each file
    # duplicating startup().
    await startup()
    # Seed default user (id=1) with a known password so FK constraints in
    # user-scoped tables are satisfied and route tests can log in.
    async with get_db() as conn:
        await conn.execute(
            "INSERT OR IGNORE INTO users (id, username, password_hash) VALUES (1, ?, ?)",
            ("test", bcrypt.hashpw(b"test1234", bcrypt.gensalt()).decode("ascii")),
        )
        await conn.commit()
    try:
        yield str(path)
    finally:
        await shutdown()
