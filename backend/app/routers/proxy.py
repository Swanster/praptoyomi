from __future__ import annotations
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
import httpx

from app.config import settings
from app.deps import http_dep
from app.services.proxy import stream_image


router = APIRouter(prefix="/proxy", tags=["proxy"])


@router.get("/image")
async def proxy_image(
    url: str = Query(...),
    referer: str | None = Query(default=None),
    http: httpx.AsyncClient = Depends(http_dep),
):
    allowed = list(settings.proxy_allowed_hosts or [])
    return StreamingResponse(
        stream_image(url, referer, allowed, http),
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=86400, immutable"},
    )
