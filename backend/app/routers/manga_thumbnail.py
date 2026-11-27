from __future__ import annotations
from fastapi import APIRouter, Depends
from fastapi.responses import Response
import httpx

from app import config
from app.deps import get_current_user, http_dep


router = APIRouter(
    prefix="/v1/manga",
    tags=["manga-thumbnail"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/{manga_id}/thumbnail")
async def get_thumbnail(
    manga_id: int,
    http: httpx.AsyncClient = Depends(http_dep),
) -> Response:
    """Proxy Suwayomi's /api/v1/manga/{id}/thumbnail.

    The frontend receives `thumbnailUrl` like `/api/v1/manga/23/thumbnail`
    from the backend (which originally came from Suwayomi). The browser
    requests it through the same Next.js rewrite that hits FastAPI on
    /api/v1/..., so this route exists to forward the binary back. We pass
    through whatever Suwayomi returns (content-type, status) so the cache
    headers Suwayomi sets (e.g. `Cache-Control: max-age=86400`) survive.
    """
    upstream = f"{config.settings.suwayomi_page_base_url}/api/v1/manga/{manga_id}/thumbnail"
    r = await http.get(upstream)
    return Response(
        content=r.content,
        status_code=r.status_code,
        media_type=r.headers.get("content-type"),
        headers={k: v for k, v in r.headers.items() if k.lower() in {"cache-control"}},
    )
