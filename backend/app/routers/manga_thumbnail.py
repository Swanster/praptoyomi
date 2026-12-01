from __future__ import annotations
from fastapi import APIRouter, Depends
from fastapi.responses import Response, StreamingResponse
import httpx

from app import config
from app.deps import get_current_user, http_dep
from app.errors import APIError


router = APIRouter(
    prefix="/v1/manga",
    tags=["manga-thumbnail"],
    dependencies=[Depends(get_current_user)],
)

SAFE_THUMBNAIL_TYPES = frozenset({
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
    "image/avif",
})
MAX_THUMBNAIL_BYTES = 50 * 1024 * 1024


@router.get("/{manga_id}/thumbnail")
async def get_thumbnail(
    manga_id: int,
    http: httpx.AsyncClient = Depends(http_dep),
) -> Response:
    """Proxy Suwayomi's /api/v1/manga/{id}/thumbnail.

    The frontend receives `thumbnailUrl` like `/api/v1/manga/23/thumbnail`
    from the backend (which originally came from Suwayomi). The browser
    requests it through the same Next.js rewrite that hits FastAPI on
    /api/v1/..., so this route exists to forward the binary back. Only
    safe raster image MIME types are allowed and responses are streamed
    with a size cap and `X-Content-Type-Options: nosniff`.
    """
    upstream = f"{config.settings.suwayomi_page_base_url}/api/v1/manga/{manga_id}/thumbnail"
    req = http.build_request("GET", upstream)
    resp = await http.send(req, follow_redirects=False, stream=True)
    if resp.status_code in (301, 302, 303, 307, 308):
        await resp.aclose()
        raise APIError("upstream_error", f"upstream redirect {resp.status_code}", status_code=502)
    if resp.status_code >= 400:
        status = resp.status_code
        await resp.aclose()
        return Response(
            content=b"",
            status_code=status,
            headers={"X-Content-Type-Options": "nosniff"},
        )

    mime = (resp.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    if mime not in SAFE_THUMBNAIL_TYPES:
        await resp.aclose()
        raise APIError("upstream_error", "unsupported thumbnail media type", status_code=502)

    cl = resp.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > MAX_THUMBNAIL_BYTES:
        await resp.aclose()
        raise APIError("upstream_error", "upstream thumbnail too large", status_code=502)

    headers = {"X-Content-Type-Options": "nosniff"}
    raw_cc = resp.headers.get("cache-control")
    if raw_cc:
        parts = [p.strip() for p in raw_cc.split(",") if p.strip() and p.strip().lower() != "public"]
        if not any(p.lower() == "private" for p in parts):
            parts.insert(0, "private")
        headers["Cache-Control"] = ", ".join(parts)

    async def _iter():
        received = 0
        try:
            async for chunk in resp.aiter_bytes():
                received += len(chunk)
                if received > MAX_THUMBNAIL_BYTES:
                    raise APIError("upstream_error", "upstream thumbnail too large", status_code=502)
                yield chunk
        finally:
            await resp.aclose()

    return StreamingResponse(
        _iter(),
        status_code=resp.status_code,
        media_type=mime,
        headers=headers,
    )
