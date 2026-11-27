from __future__ import annotations


async def enrich_manga_rows(
    rows: list[dict],
    suwayomi,
    cache,
    include_chapter_meta: bool = False,
) -> list[dict]:
    """Attach title, thumbnailUrl, and optional chapter metadata from Suwayomi.

    Caches per manga under `manga_enrichment:{manga_id}` for 1h. Per-row
    Suwayomi errors fall back to None values so one bad manga never fails
    the list.
    """
    if suwayomi is None or cache is None:
        return rows

    for row in rows:
        key = f"manga_enrichment:{row['manga_id']}"
        cached = cache.get(key)
        if cached is None:
            try:
                result = await suwayomi.fetch_manga_and_chapters(row["manga_id"])
                payload = result["fetchMangaAndChapters"]
                manga = payload["manga"]
                chapters = {
                    int(ch["id"]): {
                        "name": ch.get("name"),
                        "chapterNumber": ch.get("chapterNumber"),
                    }
                    for ch in (payload.get("chapters") or [])
                    if "id" in ch
                }
                cached = {
                    "title": manga.get("title"),
                    "thumbnailUrl": manga.get("thumbnailUrl"),
                    "chapters": chapters,
                }
                cache.set(key, cached, ttl_seconds=3600)
            except Exception:
                cached = {"title": None, "thumbnailUrl": None, "chapters": {}}

        row["title"] = cached.get("title")
        row["thumbnailUrl"] = cached.get("thumbnailUrl")
        if include_chapter_meta:
            ch = (cached.get("chapters") or {}).get(row.get("chapter_id"))
            row["chapter_name"] = ch.get("name") if ch else None
            row["chapter_number"] = ch.get("chapterNumber") if ch else None

    return rows
