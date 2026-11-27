from __future__ import annotations
from fastapi import APIRouter, Depends

from app.deps import cache_dep, get_current_user, suwayomi_dep
from app.services import library as lib_svc
from app.services import progress as prog_svc
from app.services.cache import TTLCacheWrapper
from app.services.suwayomi import SuwayomiClient


router = APIRouter(prefix="/manga", tags=["manga"])


@router.get("/{manga_id}")
async def get_manga(
    manga_id: int,
    current_user: dict = Depends(get_current_user),
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    key = cache.make_key("manga", {"id": manga_id})
    data = cache.get(key)
    if data is None:
        data = await suwayomi.fetch_manga_and_chapters(manga_id)
        cache.set(key, data, ttl_seconds=3600)
    prog_map = await prog_svc.get_manga_progress(current_user["id"], manga_id)
    in_lib = await lib_svc.is_in_library(current_user["id"], manga_id)
    payload = data["fetchMangaAndChapters"]
    manga = {**payload["manga"], "inLibrary": in_lib}
    chapters = [
        {
            **ch,
            "isRead": bool(p["is_completed"]) if (p := prog_map.get(ch["id"])) else False,
            "lastPageRead": int(p["last_page"]) if p else 0,
        }
        for ch in payload.get("chapters", [])
    ]
    return {**data, "fetchMangaAndChapters": {**payload, "manga": manga, "chapters": chapters}}
