from __future__ import annotations
from fastapi import APIRouter

from app.services import settings as s
from app.schemas.settings import SettingIn, SettingOut


router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
async def all_settings() -> dict[str, str]:
    return await s.get_all_settings()


@router.get("/{key}", response_model=SettingOut | None)
async def get_one(key: str):
    val = await s.get_setting(key)
    if val is None:
        return None
    return SettingOut(key=key, value=val)


@router.put("/{key}")
async def set_one(key: str, body: SettingIn) -> dict:
    await s.set_setting(key, body.value)
    return {"ok": True, "key": key, "value": body.value}
