from __future__ import annotations
from fastapi import APIRouter, Depends, Query

from app.deps import cache_dep, suwayomi_dep, get_current_user
from app.services.cache import TTLCacheWrapper
from app.services.suwayomi import SuwayomiClient
from app.services import progress as prog
from app.schemas.progress import ProgressIn


router = APIRouter(prefix="/progress", tags=["progress"])


@router.post("")
async def post_progress(
    body: ProgressIn,
    current_user: dict = Depends(get_current_user),
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    is_completed = body.total > 0 and body.page >= body.total
    await prog.upsert_progress(
        body.source_id, body.manga_id, body.chapter_id, body.page, body.total, user_id=current_user["id"]
    )
    try:
        await suwayomi.update_chapter(
            chapter_id=body.chapter_id,
            last_page_read=body.page,
            is_read=is_completed,
        )
    except Exception:
        pass
    cache.invalidate_prefix("manga")
    return {"ok": True, "is_completed": is_completed}


@router.get("/continue")
async def continue_reading(
    current_user: dict = Depends(get_current_user),
    limit: int = Query(20, ge=1, le=100),
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> list[dict]:
    return await prog.list_continue_reading(
        limit=limit, user_id=current_user["id"], suwayomi=suwayomi, cache=cache
    )
