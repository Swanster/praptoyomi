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


async def list_library(suwayomi=None, cache=None) -> list[dict]:
    """Return all library_manga rows, each enriched with title and
    thumbnailUrl from Suwayomi. Per-row Suwayomi failures fall back to
    nulls; the endpoint never fails for one bad manga. Cached for 1h
    per manga id under the `manga_enriched` prefix so a home-page hit
    doesn't fan out to Suwayomi on every navigation."""
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT source_id, manga_id, added_at FROM library_manga ORDER BY added_at DESC"
        )
        rows = [dict(r) for r in await cur.fetchall()]

    if suwayomi is None or cache is None:
        return rows

    out: list[dict] = []

    for row in rows:
        mid = row["manga_id"]
        key = cache.make_key("manga_enriched", {"id": mid})
        cached = cache.get(key)
        if cached is not None:
            title, thumb = cached["title"], cached["thumbnailUrl"]
        else:
            title = thumb = None
            try:
                data = await suwayomi.fetch_manga_and_chapters(mid)
                manga = (data.get("fetchMangaAndChapters") or {}).get("manga") or {}
                title = manga.get("title")
                thumb = manga.get("thumbnailUrl")
                cache.set(key, {"title": title, "thumbnailUrl": thumb}, ttl_seconds=3600)
            except Exception:
                pass
        out.append({
            "source_id": row["source_id"],
            "manga_id": mid,
            "added_at": row["added_at"],
            "title": title,
            "thumbnailUrl": thumb,
        })
    return out
