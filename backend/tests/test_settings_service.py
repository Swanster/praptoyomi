import pytest
from app.services import settings as s


@pytest.mark.asyncio
async def test_set_and_get(db_path):
    assert await s.get_setting("theme", user_id=1) is None
    await s.set_setting("theme", "dark", user_id=1)
    assert await s.get_setting("theme", user_id=1) == "dark"


@pytest.mark.asyncio
async def test_set_unknown_key_rejects(db_path):
    with pytest.raises(ValueError):
        await s.set_setting("nope", "x", user_id=1)


@pytest.mark.asyncio
async def test_get_all(db_path):
    await s.set_setting("theme", "dark", user_id=1)
    await s.set_setting("nsfw_enabled", "1", user_id=1)
    all_ = await s.get_all_settings(user_id=1)
    assert all_["theme"] == "dark" and all_["nsfw_enabled"] == "1"
