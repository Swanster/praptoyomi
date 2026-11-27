import pytest
from app.services import progress as p


@pytest.mark.asyncio
async def test_upsert_then_update(db_path):
    await p.upsert_progress("s1", 1, 9, 0, 10)
    res = await p.list_continue_reading()
    assert len(res) == 1 and res[0]["is_completed"] == 0
    await p.upsert_progress("s1", 1, 9, 10, 10)
    res = await p.list_continue_reading()
    assert res[0]["is_completed"] == 1


@pytest.mark.asyncio
async def test_continue_reading_dedups_per_manga_and_enriches(db_path):
    from app.services.cache import TTLCacheWrapper

    class FakeSuw:
        async def fetch_manga_and_chapters(self, manga_id: int):
            return {"fetchMangaAndChapters": {
                "manga": {"id": manga_id, "title": "Overgeared", "thumbnailUrl": "/api/v1/manga/1/thumbnail"},
                "chapters": [
                    {"id": 9, "name": "Ch. 1", "chapterNumber": 1},
                    {"id": 10, "name": "Ch. 2", "chapterNumber": 2},
                ],
            }}

    await p.upsert_progress("s1", 1, 9, 5, 10)
    await p.upsert_progress("s1", 1, 10, 3, 12)
    res = await p.list_continue_reading(suwayomi=FakeSuw(), cache=TTLCacheWrapper())
    assert len(res) == 1
    assert res[0]["chapter_id"] == 10
    assert res[0]["title"] == "Overgeared"
    assert res[0]["thumbnailUrl"] == "/api/v1/manga/1/thumbnail"
    assert res[0]["chapter_number"] == 2
    assert res[0]["chapter_name"] == "Ch. 2"
