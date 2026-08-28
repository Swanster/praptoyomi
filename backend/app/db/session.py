from __future__ import annotations
import os
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

from app import config


SCHEMA_PATH = Path(__file__).parent / "schema.sql"


async def _apply_schema(conn: aiosqlite.Connection) -> None:
    sql = SCHEMA_PATH.read_text()
    await conn.executescript(sql)
    await conn.commit()


@asynccontextmanager
async def get_db():
    os.makedirs(os.path.dirname(config.settings.db_path) or ".", exist_ok=True)
    async with aiosqlite.connect(config.settings.db_path) as conn:
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA journal_mode = WAL")
        await conn.execute("PRAGMA foreign_keys = ON")
        yield conn


async def init_db() -> None:
    os.makedirs(os.path.dirname(config.settings.db_path) or ".", exist_ok=True)
    async with aiosqlite.connect(config.settings.db_path) as conn:
        await _apply_schema(conn)
