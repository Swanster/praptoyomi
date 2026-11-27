from __future__ import annotations
from fastapi import APIRouter, Depends, Query

from app.deps import cache_dep, suwayomi_dep, get_current_user
from app.services.cache import TTLCacheWrapper
from app.services.suwayomi import SuwayomiClient
from app.services import settings as settings_svc


router = APIRouter(
    prefix="/sources",
    tags=["sources"],
    dependencies=[Depends(get_current_user)],
)


@router.get("")
async def list_sources(
    lang: str | None = Query(default=None),
    nsfw: bool | None = Query(default=None),
    current_user: dict = Depends(get_current_user),
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    nsfw_setting = (await settings_svc.get_setting("nsfw_enabled", user_id=current_user["id"])) == "1"
    effective_nsfw = nsfw if nsfw is not None else nsfw_setting
    lang_list = [s.strip() for s in lang.split(",")] if lang else None
    key = cache.make_key("sources", {"lang": lang_list, "nsfw": effective_nsfw})
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = await suwayomi.list_sources(lang=lang_list, nsfw=effective_nsfw)
    cache.set(key, data, ttl_seconds=6 * 3600)
    return data


@router.get("/{source_id}")
async def get_source(
    source_id: str,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    key = cache.make_key("source", {"id": source_id})
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = await suwayomi.get_source(source_id)
    cache.set(key, data, ttl_seconds=3600)
    return data


@router.get("/{source_id}/popular")
async def popular(
    source_id: str, page: int = 1,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    key = cache.make_key("popular", {"id": source_id, "page": page})
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = await suwayomi.fetch_source_manga(source_id, "POPULAR", page)
    cache.set(key, data, ttl_seconds=6 * 3600)
    return data


@router.get("/{source_id}/latest")
async def latest(
    source_id: str, page: int = 1,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    key = cache.make_key("latest", {"id": source_id, "page": page})
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = await suwayomi.fetch_source_manga(source_id, "LATEST", page)
    cache.set(key, data, ttl_seconds=6 * 3600)
    return data


@router.get("/{source_id}/search")
async def search(
    source_id: str, q: str = Query(min_length=1), page: int = 1,
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    return await suwayomi.fetch_source_manga(source_id, "SEARCH", page, query=q)
