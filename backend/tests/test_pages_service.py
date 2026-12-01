import pytest
import respx
from httpx import AsyncClient, Response

from app.services.pages import (
    fetch_and_rewrite, stream_page_image, clear_chapter_cache, _paths
)
from app.services.suwayomi import SuwayomiClient


SUW = "http://suwayomi:4567/api/graphql"
PAGE_BASE = "http://suwayomi:4567"


def gql(payload):
    return Response(200, json=payload)


@pytest.mark.asyncio
@respx.mock
async def test_fetch_and_rewrite_returns_app_owned_paths():
    respx.post(SUW).mock(return_value=gql({"data": {"fetchChapterPages": {
        "pages": [
            "/api/v1/manga/1/chapter/2/page/0?referer=https://komiku",
            "/api/v1/manga/1/chapter/2/page/1?referer=https://komiku",
        ],
        "chapter": {"id": 9, "mangaId": 1, "sourceId": "a:en", "pageCount": 2},
    }}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        out = await fetch_and_rewrite(9, c)
    assert out["chapter_id"] == 9
    assert out["manga_id"] == 1
    # sourceId was dropped from the response: the read page already has
    # it from its URL, and `ChapterType` in Suwayomi v2.x has no such field.
    assert "source_id" not in out
    assert out["page_count"] == 2
    assert out["pages"] == ["/api/chapter/9/page/0", "/api/chapter/9/page/1"]
    # The original Suwayomi paths are stored for the stream endpoint.
    assert _paths[(9, 0)] == "/api/v1/manga/1/chapter/2/page/0?referer=https://komiku"
    assert _paths[(9, 1)] == "/api/v1/manga/1/chapter/2/page/1?referer=https://komiku"


@pytest.mark.asyncio
@respx.mock
async def test_stream_page_image_proxies_to_suwayomi(monkeypatch):
    monkeypatch.setattr("app.services.pages.SUWAYOMI_PAGE_BASE_URL", PAGE_BASE)
    # Populate the path map directly.
    from app.services.pages import _paths
    _paths[(9, 0)] = "/api/v1/manga/1/chapter/2/page/0?referer=https://komiku"
    _paths[(9, 1)] = "/api/v1/manga/1/chapter/2/page/1?referer=https://komiku"

    respx.get(f"{PAGE_BASE}/api/v1/manga/1/chapter/2/page/0").mock(return_value=Response(
        200, content=b"\xff\xd8FAKE", headers={"content-type": "image/jpeg"}))
    respx.get(f"{PAGE_BASE}/api/v1/manga/1/chapter/2/page/1").mock(return_value=Response(
        200, content=b"\xff\xd8FAKE2", headers={"content-type": "image/jpeg"}))

    async with AsyncClient(follow_redirects=False) as http:
        c = SuwayomiClient(SUW, http)
        body0 = b""
        async for chunk in stream_page_image(9, 0, c, http):
            body0 += chunk
        body1 = b""
        async for chunk in stream_page_image(9, 1, c, http):
            body1 += chunk
    assert body0 == b"\xff\xd8FAKE"
    assert body1 == b"\xff\xd8FAKE2"
    # Verify the upstream was actually called (status 200 came from respx).
    clear_chapter_cache(9)


@pytest.mark.asyncio
@respx.mock
async def test_stream_page_image_404_for_unknown_index():
    respx.post(SUW).mock(return_value=gql({"data": {"fetchChapterPages": {"pages": [], "chapter": {"id": 999, "mangaId": 0, "pageCount": 0}}}}))
    from app.errors import APIError
    async with AsyncClient(follow_redirects=False) as http:
        c = SuwayomiClient(SUW, http)
        with pytest.raises(APIError) as exc:
            async for _ in stream_page_image(999, 0, c, http):
                pass
    assert exc.value.status_code == 404


@pytest.mark.asyncio
@respx.mock
async def test_fetch_and_rewrite_evicts_oldest_paths_over_cap(monkeypatch):
    import app.services.pages as pages_svc
    _paths.clear()
    monkeypatch.setattr(pages_svc, "MAX_CACHED_PATHS", 3)
    respx.post(SUW).mock(side_effect=[
        gql({"data": {"fetchChapterPages": {
            "pages": ["/p/10/0", "/p/10/1"],
            "chapter": {"id": 10, "mangaId": 1, "pageCount": 2},
        }}}),
        gql({"data": {"fetchChapterPages": {
            "pages": ["/p/11/0", "/p/11/1"],
            "chapter": {"id": 11, "mangaId": 1, "pageCount": 2},
        }}}),
    ])
    try:
        async with AsyncClient() as http:
            c = SuwayomiClient(SUW, http)
            await fetch_and_rewrite(10, c)
            await fetch_and_rewrite(11, c)
        assert len(_paths) == 3
        assert (10, 0) not in _paths
        assert (10, 1) in _paths
        assert (11, 0) in _paths
        assert (11, 1) in _paths
    finally:
        _paths.clear()
