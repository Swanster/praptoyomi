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
    rows = await lib.list_library()
    assert {(r["source_id"], r["manga_id"]) for r in rows} == {("a:en", 1), ("a:en", 2)}
