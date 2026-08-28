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
