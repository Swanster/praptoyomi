from __future__ import annotations
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
import httpx

from app.deps import get_current_user, http_dep, suwayomi_dep
from app.services.suwayomi import SuwayomiClient
from app.services.pages import stream_page_image


router = APIRouter(
    prefix="/chapter",
    tags=["chapter"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/{chapter_id}/page/{page_index}")
async def get_page(
    chapter_id: int,
    page_index: int,
    http: httpx.AsyncClient = Depends(http_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
):
    generator = stream_page_image(chapter_id, page_index, suwayomi, http)
    return StreamingResponse(
        generator,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "private, max-age=86400, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )
