from __future__ import annotations
from fastapi import APIRouter, Depends

from app.deps import cache_dep, suwayomi_dep
from app.services.cache import TTLCacheWrapper
from app.services.suwayomi import SuwayomiClient


router = APIRouter(prefix="/manga", tags=["manga"])


@router.get("/{manga_id}")
async def get_manga(
    manga_id: int,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    key = cache.make_key("manga", {"id": manga_id})
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = await suwayomi.fetch_manga_and_chapters(manga_id)
    cache.set(key, data, ttl_seconds=3600)
    return data
