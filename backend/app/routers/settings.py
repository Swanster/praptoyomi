from __future__ import annotations
from fastapi import APIRouter, Depends

from app.deps import get_current_user
from app.errors import APIError
from app.services import settings as s
from app.schemas.settings import SettingIn, SettingOut


router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
async def all_settings(current_user: dict = Depends(get_current_user)) -> dict[str, str]:
    return await s.get_all_settings(user_id=current_user["id"])


@router.get("/{key}", response_model=SettingOut | None)
async def get_one(key: str, current_user: dict = Depends(get_current_user)):
    val = await s.get_setting(key, user_id=current_user["id"])
    if val is None:
        return None
    return SettingOut(key=key, value=val)


@router.put("/{key}")
async def set_one(key: str, body: SettingIn, current_user: dict = Depends(get_current_user)) -> dict:
    try:
        await s.set_setting(key, body.value, user_id=current_user["id"])
    except ValueError as exc:
        raise APIError("invalid_setting", str(exc), status_code=400)
    return {"ok": True, "key": key, "value": body.value}
