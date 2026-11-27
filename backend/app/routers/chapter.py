from __future__ import annotations
from fastapi import APIRouter, Depends

from app.deps import cache_dep, get_current_user, suwayomi_dep
from app.services.cache import TTLCacheWrapper
from app.services.suwayomi import SuwayomiClient
from app.services.pages import fetch_and_rewrite


router = APIRouter(
    prefix="/chapter",
    tags=["chapter"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/{chapter_id}/pages")
async def get_pages(
    chapter_id: int,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    # We cache the REWRITTEN payload (app-owned URLs), not the raw Suwayomi
    # response. The raw Suwayomi paths are remembered by services/pages.py
    # in the in-process _paths map for the streaming endpoint.
    key = cache.make_key("pages", {"id": chapter_id})
    cached = cache.get(key)
    if cached is not None:
        return cached
    out = await fetch_and_rewrite(chapter_id, suwayomi)
    cache.set(key, out, ttl_seconds=30 * 60)
    return out
