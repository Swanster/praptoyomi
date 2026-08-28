from __future__ import annotations
from app.db.session import get_db


async def add_to_library(source_id: str, manga_id: int, suwayomi_client) -> dict:
    # Suwayomi is the source of truth. If it fails, do NOT mirror locally.
    res = await suwayomi_client.set_in_library(manga_id, True)
    async with get_db() as conn:
        await conn.execute(
            "INSERT OR IGNORE INTO library_manga (source_id, manga_id) VALUES (?, ?)",
            (source_id, manga_id),
        )
        await conn.commit()
    return res


async def remove_from_library(source_id: str, manga_id: int, suwayomi_client) -> dict:
    res = await suwayomi_client.set_in_library(manga_id, False)
    async with get_db() as conn:
        await conn.execute(
            "DELETE FROM library_manga WHERE source_id=? AND manga_id=?",
            (source_id, manga_id),
        )
        await conn.commit()
    return res


async def list_library() -> list[dict]:
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT source_id, manga_id, added_at FROM library_manga ORDER BY added_at DESC"
        )
        rows = await cur.fetchall()
    return [dict(r) for r in rows]
