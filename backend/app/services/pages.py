from __future__ import annotations
from collections import OrderedDict
import os
from typing import AsyncIterator

import httpx

from app.config import settings
from app.errors import APIError
from app.services.suwayomi import SuwayomiClient


# Bounded in-memory LRU map: (chapter_id, page_index) -> Suwayomi-relative page path.
# Populated by fetch_and_rewrite; read by stream_page_image.
MAX_CACHED_PATHS = 10_000
_paths: OrderedDict[tuple[int, int], str] = OrderedDict()


def _remember_path(key: tuple[int, int], suwayomi_path: str) -> None:
    if key in _paths:
        _paths.move_to_end(key)
    else:
        while len(_paths) >= MAX_CACHED_PATHS:
            _paths.popitem(last=False)
    _paths[key] = suwayomi_path


# Base URL the streaming proxy uses to fetch from Suwayomi. Module-level
# so tests can monkey-patch it. Defaults to settings.suwayomi_page_base_url.
SUWAYOMI_PAGE_BASE_URL: str = settings.suwayomi_page_base_url


MAX_IMAGE_BYTES = 50 * 1024 * 1024


async def fetch_and_rewrite(chapter_id: int, suwayomi: SuwayomiClient) -> dict:
    """Call fetchChapterPages; rewrite each Suwayomi-relative path to an
    app-owned URL; remember the originals in _paths so stream_page_image
    can resolve them later. The read page already has the sourceId from
    its URL params, so we don't include it in the response (and
    `ChapterType` in Suwayomi v2.x has no `sourceId` field anyway)."""
    data = await suwayomi.fetch_chapter_pages(chapter_id)
    payload = data.get("fetchChapterPages") or {}
    raw_pages: list[str] = payload.get("pages") or []
    ch = payload.get("chapter") or {}

    pages_out: list[str] = []
    for i, suwayomi_path in enumerate(raw_pages):
        _remember_path((chapter_id, i), suwayomi_path)
        pages_out.append(f"/api/chapter/{chapter_id}/page/{i}")

    return {
        "chapter_id": chapter_id,
        "manga_id": ch.get("mangaId"),
        "page_count": ch.get("pageCount") or len(raw_pages),
        "pages": pages_out,
    }

def clear_chapter_cache(chapter_id: int) -> None:
    for k in list(_paths.keys()):
        if k[0] == chapter_id:
            _paths.pop(k, None)


async def _ensure_path(chapter_id: int, page_index: int, suwayomi: SuwayomiClient) -> str:
    p = _paths.get((chapter_id, page_index))
    if p is not None:
        return p
    # Path map miss (e.g. backend restarted): re-fetch the chapter.
    await fetch_and_rewrite(chapter_id, suwayomi)
    p = _paths.get((chapter_id, page_index))
    if p is None:
        raise APIError("page_not_found", f"chapter {chapter_id} has no page {page_index}", 404)
    return p


async def stream_page_image(
    chapter_id: int,
    page_index: int,
    suwayomi: SuwayomiClient,
    http: httpx.AsyncClient,
) -> AsyncIterator[bytes]:
    if page_index < 0:
        raise APIError("page_not_found", "page index must be >= 0", 404)
    suwayomi_path = await _ensure_path(chapter_id, page_index, suwayomi)
    if not suwayomi_path.startswith("/") or suwayomi_path.startswith("//"):
        raise APIError("upstream_error", "invalid upstream page path", 502)
    upstream = f"{SUWAYOMI_PAGE_BASE_URL}{suwayomi_path}"
    req = http.build_request("GET", upstream)
    resp = await http.send(req, follow_redirects=False, stream=True)
    try:
        if resp.status_code in (301, 302, 303, 307, 308):
            raise APIError("upstream_error", f"upstream redirect {resp.status_code}", 502)
        if resp.status_code >= 400:
            raise APIError("upstream_error", f"upstream {resp.status_code}", 502)
        cl = resp.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > MAX_IMAGE_BYTES:
            raise APIError("upstream_error", "upstream image too large", 502)
        received = 0
        async for chunk in resp.aiter_bytes():
            received += len(chunk)
            if received > MAX_IMAGE_BYTES:
                raise APIError("upstream_error", "upstream image too large", 502)
            yield chunk
    finally:
        await resp.aclose()
