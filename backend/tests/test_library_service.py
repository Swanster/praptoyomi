import pytest
from app.services import library as lib
from app.db.session import get_db


class FakeSuwayomi:
    def __init__(self):
        self.calls = []

    async def set_in_library(self, manga_id, in_library):
        self.calls.append((manga_id, in_library))
        return {"updateManga": {"manga": {"id": manga_id, "inLibrary": in_library}}}


@pytest.mark.asyncio
async def test_add_calls_set_in_library_true_and_mirrors(db_path):
    sw = FakeSuwayomi()
    await lib.add_to_library("a:en", 1, sw)
    assert sw.calls == [(1, True)]
    async with get_db() as conn:
        row = (await (await conn.execute("SELECT * FROM library_manga WHERE source_id='a:en' AND manga_id=1")).fetchone())
    assert row is not None


@pytest.mark.asyncio
async def test_remove_calls_set_in_library_false_and_deletes_mirror(db_path):
    sw = FakeSuwayomi()
    await lib.add_to_library("a:en", 1, sw)
    await lib.remove_from_library("a:en", 1, sw)
    assert sw.calls[-1] == (1, False)
    async with get_db() as conn:
        row = (await (await conn.execute("SELECT * FROM library_manga WHERE source_id='a:en' AND manga_id=1")).fetchone())
    assert row is None


@pytest.mark.asyncio
async def test_add_does_not_mirror_when_suwayomi_fails(db_path):
    class Broken:
        async def set_in_library(self, manga_id, in_library):
            raise RuntimeError("upstream down")

    with pytest.raises(RuntimeError):
        await lib.add_to_library("a:en", 1, Broken())
    async with get_db() as conn:
        row = (await (await conn.execute("SELECT * FROM library_manga WHERE source_id='a:en' AND manga_id=1")).fetchone())
    assert row is None


@pytest.mark.asyncio
async def test_list_returns_all_rows(db_path):
    sw = FakeSuwayomi()
    await lib.add_to_library("a:en", 1, sw)
    await lib.add_to_library("a:en", 2, sw)
    rows = await lib.list_library(user_id=1)
    assert {(r["source_id"], r["manga_id"]) for r in rows} == {("a:en", 1), ("a:en", 2)}


class _FakeSuwayomiWithManga:
    def __init__(self, by_id: dict[int, dict]):
        self._by_id = by_id
        self.calls: list[int] = []

    async def fetch_manga_and_chapters(self, manga_id: int) -> dict:
        self.calls.append(manga_id)
        m = self._by_id[manga_id]
        return {"fetchMangaAndChapters": {"manga": {
            "id": manga_id, "title": m["title"], "thumbnailUrl": m["thumbnail_url"],
            "sourceId": "a:en",
        }}}

    async def set_in_library(self, manga_id, in_library):
        return {"updateManga": {"manga": {"id": manga_id, "inLibrary": in_library}}}


@pytest.mark.asyncio
async def test_list_library_enriches_with_title_and_thumb(db_path):
    from app.services.cache import TTLCacheWrapper
    sw = _FakeSuwayomiWithManga({1: {"title": "Solo Leveling", "thumbnail_url": "/thumb/1.png"}})
    await lib.add_to_library("a:en", 1, sw)
    rows = await lib.list_library(user_id=1, suwayomi=sw, cache=TTLCacheWrapper())
    assert len(rows) == 1
    assert rows[0]["source_id"] == "a:en"
    assert rows[0]["manga_id"] == 1
    assert rows[0]["title"] == "Solo Leveling"
    assert rows[0]["thumbnailUrl"] == "/thumb/1.png"


@pytest.mark.asyncio
async def test_list_library_swallows_suwayomi_errors_per_row(db_path):
    from app.services.cache import TTLCacheWrapper
    class _Partial:
        async def fetch_manga_and_chapters(self, manga_id):
            if manga_id == 1:
                raise RuntimeError("boom")
            return {"fetchMangaAndChapters": {"manga": {
                "id": manga_id, "title": "OK", "thumbnailUrl": "/t/2",
                "sourceId": "a:en",
            }}}
        async def set_in_library(self, manga_id, in_library):
            return {"updateManga": {"manga": {"id": manga_id, "inLibrary": in_library}}}
    sw = _Partial()
    await lib.add_to_library("a:en", 1, sw)
    await lib.add_to_library("a:en", 2, sw)
    rows = await lib.list_library(user_id=1, suwayomi=sw, cache=TTLCacheWrapper())
    by_mid = {r["manga_id"]: r for r in rows}
    assert by_mid[1]["title"] is None and by_mid[1]["thumbnailUrl"] is None
    assert by_mid[2]["title"] == "OK" and by_mid[2]["thumbnailUrl"] == "/t/2"


@pytest.mark.asyncio
async def test_list_library_uses_cache_for_repeat_calls(db_path):
    from app.services.cache import TTLCacheWrapper
    sw = _FakeSuwayomiWithManga({1: {"title": "A", "thumbnail_url": "/1"}})
    await lib.add_to_library("a:en", 1, sw)
    cache = TTLCacheWrapper()
    await lib.list_library(user_id=1, suwayomi=sw, cache=cache)
    calls_after_first = list(sw.calls)
    await lib.list_library(user_id=1, suwayomi=sw, cache=cache)
    assert sw.calls == calls_after_first


@pytest.mark.asyncio
async def test_remove_is_scoped_to_user_id_and_preserves_other_users(db_path):
    async with get_db() as conn:
        await conn.execute(
            "INSERT INTO users (id, username, password_hash) VALUES (2, 'other', 'hash')"
        )
        await conn.commit()

    sw = FakeSuwayomi()
    await lib.add_to_library("a:en", 1, sw, user_id=1)
    await lib.add_to_library("a:en", 1, sw, user_id=2)

    await lib.remove_from_library("a:en", 1, sw, user_id=2)
    # User 1's library row must remain untouched and Suwayomi should not flip inLibrary=False yet.
    user1_rows = await lib.list_library(user_id=1)
    user2_rows = await lib.list_library(user_id=2)
    assert len(user1_rows) == 1
    assert len(user2_rows) == 0
    assert (1, False) not in sw.calls

    # Once User 1 also removes it, Suwayomi flips inLibrary=False.
    await lib.remove_from_library("a:en", 1, sw, user_id=1)
    assert sw.calls[-1] == (1, False)
    assert await lib.list_library(user_id=1) == []
