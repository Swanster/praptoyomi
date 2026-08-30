from __future__ import annotations
from fastapi import APIRouter, Depends

from app.deps import cache_dep, suwayomi_dep, get_current_user
from app.services.cache import TTLCacheWrapper
from app.services.suwayomi import SuwayomiClient
from app.services import library as lib


router = APIRouter(prefix="/library", tags=["library"])


@router.get("")
async def get_library(
    current_user: dict = Depends(get_current_user),
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> list[dict]:
    return await lib.list_library(suwayomi=suwayomi, cache=cache, user_id=current_user["id"])


@router.post("/{source_id}/{manga_id}", status_code=201)
async def add(
    source_id: str, manga_id: int,
    current_user: dict = Depends(get_current_user),
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    cache.invalidate_prefix("manga")
    await lib.add_to_library(source_id, manga_id, suwayomi, user_id=current_user["id"])
    return {"ok": True, "source_id": source_id, "manga_id": manga_id}


@router.delete("/{source_id}/{manga_id}")
async def remove(
    source_id: str, manga_id: int,
    current_user: dict = Depends(get_current_user),
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    cache.invalidate_prefix("manga")
    await lib.remove_from_library(source_id, manga_id, suwayomi, user_id=current_user["id"])
    return {"ok": True}
