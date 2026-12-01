from __future__ import annotations
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
import httpx

from app import config
from app.deps import get_current_user, http_dep
from app.services.proxy import stream_image


router = APIRouter(
    prefix="/proxy",
    tags=["proxy"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/image")
async def proxy_image(
    url: str = Query(...),
    referer: str | None = Query(default=None),
    http: httpx.AsyncClient = Depends(http_dep),
):
    allowed = list(config.settings.proxy_allowed_hosts or [])
    return StreamingResponse(
        stream_image(url, referer, allowed, http),
        media_type="image/jpeg",
        headers={
            "Cache-Control": "private, max-age=86400, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )
