from __future__ import annotations
from app.db.session import get_db
from app.services.enrichment import enrich_manga_rows


async def upsert_progress(
    source_id: str, manga_id: int, chapter_id: int,
    last_page: int, total_pages: int, user_id: int = 1,
) -> None:
    is_completed = 1 if total_pages > 0 and last_page >= total_pages else 0
    async with get_db() as conn:
        await conn.execute(
            """
            INSERT INTO reading_progress
              (user_id, source_id, manga_id, chapter_id, last_page, page_count, is_completed, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id, source_id, manga_id, chapter_id) DO UPDATE SET
              chapter_id=excluded.chapter_id,
              last_page=excluded.last_page,
              page_count=excluded.page_count,
              is_completed=excluded.is_completed,
              updated_at=CURRENT_TIMESTAMP
            """,
            (user_id, source_id, manga_id, chapter_id, last_page, total_pages, is_completed),
        )
        await conn.commit()


async def list_continue_reading(
    user_id: int = 1,
    limit: int = 20,
    suwayomi=None,
    cache=None,
) -> list[dict]:
    async with get_db() as conn:
        cur = await conn.execute(
            """
            SELECT user_id, source_id, manga_id, chapter_id, last_page, page_count, is_completed, updated_at
            FROM (
                SELECT user_id, source_id, manga_id, chapter_id, last_page, page_count, is_completed, updated_at,
                       rowid AS _rid,
                       ROW_NUMBER() OVER (
                           PARTITION BY user_id, source_id, manga_id
                           ORDER BY updated_at DESC, rowid DESC
                       ) AS rn
                FROM reading_progress
                WHERE user_id = ?
            )
            WHERE rn = 1
            ORDER BY updated_at DESC, _rid DESC
            LIMIT ?
            """,
            (user_id, limit),
        )
        rows = [dict(r) for r in await cur.fetchall()]
    return await enrich_manga_rows(rows, suwayomi, cache, include_chapter_meta=True)


async def get_manga_progress(user_id: int, manga_id: int) -> dict[int, dict]:
    """Return {chapter_id: {chapter_id, last_page, is_completed}} for a user and manga."""
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT chapter_id, last_page, is_completed FROM reading_progress "
            "WHERE user_id = ? AND manga_id = ? ORDER BY updated_at ASC",
            (user_id, manga_id),
        )
        rows = await cur.fetchall()
    return {int(r["chapter_id"]): dict(r) for r in rows}
