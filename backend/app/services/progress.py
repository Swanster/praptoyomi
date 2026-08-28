from __future__ import annotations
from app.db.session import get_db


async def upsert_progress(
    source_id: str, manga_id: int, chapter_id: int,
    last_page: int, total_pages: int,
) -> None:
    is_completed = 1 if total_pages > 0 and last_page >= total_pages else 0
    async with get_db() as conn:
        await conn.execute(
            """
            INSERT INTO reading_progress
              (source_id, manga_id, chapter_id, last_page, page_count, is_completed, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(source_id, manga_id) DO UPDATE SET
              chapter_id=excluded.chapter_id,
              last_page=excluded.last_page,
              page_count=excluded.page_count,
              is_completed=excluded.is_completed,
              updated_at=CURRENT_TIMESTAMP
            """,
            (source_id, manga_id, chapter_id, last_page, total_pages, is_completed),
        )
        await conn.commit()


async def list_continue_reading(limit: int = 20) -> list[dict]:
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT * FROM reading_progress ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        )
        rows = await cur.fetchall()
    return [dict(r) for r in rows]
