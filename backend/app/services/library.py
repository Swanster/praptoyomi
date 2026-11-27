from __future__ import annotations
from app.db.session import get_db
from app.services.enrichment import enrich_manga_rows


async def add_to_library(source_id: str, manga_id: int, suwayomi_client, user_id: int = 1) -> dict:
    # Suwayomi is the source of truth. If it fails, do NOT mirror locally.
    res = await suwayomi_client.set_in_library(manga_id, True)
    async with get_db() as conn:
        await conn.execute(
            "INSERT OR IGNORE INTO library_manga (source_id, manga_id, user_id) VALUES (?, ?, ?)",
            (source_id, manga_id, user_id),
        )
        await conn.commit()
    return res


async def remove_from_library(source_id: str, manga_id: int, suwayomi_client, user_id: int = 1) -> dict:
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT 1 FROM library_manga WHERE manga_id=? AND user_id!=? LIMIT 1",
            (manga_id, user_id),
        )
        other_user_has = await cur.fetchone() is not None
        res: dict = {"ok": True}
        if not other_user_has:
            res = await suwayomi_client.set_in_library(manga_id, False)
        await conn.execute(
            "DELETE FROM library_manga WHERE user_id=? AND source_id=? AND manga_id=?",
            (user_id, source_id, manga_id),
        )
        await conn.commit()
    return res


async def is_in_library(user_id: int, manga_id: int) -> bool:
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT 1 FROM library_manga WHERE user_id = ? AND manga_id = ? LIMIT 1",
            (user_id, manga_id),
        )
        return await cur.fetchone() is not None


async def list_library(user_id: int, suwayomi=None, cache=None) -> list[dict]:
    """Return all library_manga rows, each enriched with title and
    thumbnailUrl from Suwayomi."""
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT source_id, manga_id, added_at FROM library_manga WHERE user_id = ? ORDER BY added_at DESC",
            (user_id,),
        )
        rows = [dict(r) for r in await cur.fetchall()]

    return await enrich_manga_rows(rows, suwayomi, cache)
