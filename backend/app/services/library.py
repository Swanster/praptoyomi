from __future__ import annotations
from app.db.session import get_db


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
    res = await suwayomi_client.set_in_library(manga_id, False)
    async with get_db() as conn:
        await conn.execute(
            "DELETE FROM library_manga WHERE source_id=? AND manga_id=?",
            (source_id, manga_id),
        )
        await conn.commit()
    return res


async def list_library(user_id: int, suwayomi=None, cache=None) -> list[dict]:
    """Return all library_manga rows, each enriched with title and
    thumbnailUrl from Suwayomi. Per-row Suwayomi failures fall back to
    nulls; the endpoint never fails for one bad manga. Cached for 1h
    per manga id under the `manga_enrichment` prefix so a home-page hit
    doesn't fan out to Suwayomi on every navigation."""
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT source_id, manga_id, added_at FROM library_manga WHERE user_id = ? ORDER BY added_at DESC",
            (user_id,),
        )
        rows = [dict(r) for r in await cur.fetchall()]

    if suwayomi is not None and cache is not None:
        for row in rows:
            key = f"manga_enrichment:{row['manga_id']}"
            cached = cache.get(key)
            if cached is not None:
                row.update(cached)
            else:
                try:
                    result = await suwayomi.fetch_manga_and_chapters(row["manga_id"])
                    manga = result["fetchMangaAndChapters"]["manga"]
                    enriched = {"title": manga["title"], "thumbnailUrl": manga["thumbnailUrl"]}
                    cache.set(key, enriched, ttl_seconds=3600)
                    row.update(enriched)
                except Exception:
                    row["title"] = None
                    row["thumbnailUrl"] = None

    return rows
