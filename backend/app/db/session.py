from __future__ import annotations
import os
from pathlib import Path

import aiosqlite

from app import config


SCHEMA_PATH = Path(__file__).parent / "schema.sql"


async def _apply_schema(conn: aiosqlite.Connection) -> None:
    sql = SCHEMA_PATH.read_text()
    await conn.executescript(sql)
    await conn.commit()


class get_db:
    """Async context manager for database connections.

    Implemented as a class (not @asynccontextmanager) because FastAPI's
    dependency-resolution detects @asynccontextmanager-decorated functions
    as async-generator callables and tries to re-wrap them, raising TypeError.
    """

    async def __aenter__(self) -> aiosqlite.Connection:
        os.makedirs(os.path.dirname(config.settings.db_path) or ".", exist_ok=True)
        self.conn = await aiosqlite.connect(config.settings.db_path)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA journal_mode = WAL")
        await self.conn.execute("PRAGMA foreign_keys = ON")
        return self.conn

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.conn.close()


async def init_db() -> None:
    os.makedirs(os.path.dirname(config.settings.db_path) or ".", exist_ok=True)
    async with aiosqlite.connect(config.settings.db_path) as conn:
        await _apply_schema(conn)
