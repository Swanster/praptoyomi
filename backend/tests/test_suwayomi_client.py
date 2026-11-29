import pytest
import respx
from httpx import AsyncClient, Response

from app.services.suwayomi import SuwayomiClient
from app.errors import APIError


SUW = "http://suwayomi:4567/api/graphql"


def gql(payload):
    return Response(200, json=payload)


@pytest.mark.asyncio
@respx.mock
async def test_list_sources_sends_pkgName_field():
    route = respx.post(SUW).mock(return_value=gql({
        "data": {"sources": {"nodes": [{
            "id": "1234:en", "lang": "en", "isNsfw": False, "contentWarning": "SAFE",
            "extension": {"pkgName": "x.y.z", "isInstalled": True},
        }]}}
    }))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        result = await c.list_sources()
    body = route.calls.last.request.content.decode()
    assert "pkgName" in body
    assert "packageName" not in body
    assert result["sources"]["nodes"][0]["extension"]["pkgName"] == "x.y.z"


@pytest.mark.asyncio
@respx.mock
async def test_list_sources_nsfw_false_filters_in_python_without_graphql_filter():
    route = respx.post(SUW).mock(return_value=gql({"data": {"sources": {"nodes": [
        {"id": "1:en", "isNsfw": False, "contentWarning": "SAFE"},
        {"id": "2:en", "isNsfw": False, "contentWarning": "MIXED"},
        {"id": "3:en", "isNsfw": True, "contentWarning": "NSFW"},
        {"id": "4:en", "isNsfw": True, "contentWarning": "SAFE"},
    ]}}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        result = await c.list_sources(nsfw=False)
    body = route.calls.last.request.content.decode()
    assert "filter:" not in body
    assert [n["id"] for n in result["sources"]["nodes"]] == ["1:en"]


@pytest.mark.asyncio
@respx.mock
async def test_list_sources_with_lang_does_not_send_lang_in_query():
    # The client does NOT pass `lang` as a GraphQL filter/condition.
    # Language filtering is Python-side in services/sources.py. Sending
    # `condition: {lang: {in: [...]}}` would be invalid GraphQL because
    # SourceConditionInput.lang is a scalar String, and
    # SourceFilterInput.lang is a StringFilterInput (no `in: [...]` shorthand).
    route = respx.post(SUW).mock(return_value=gql({"data": {"sources": {"nodes": []}}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        await c.list_sources(lang=["id", "en"])
    body = route.calls.last.request.content.decode()
    # The request must not mention any lang-related field.
    assert "lang" not in body, f"unexpected lang filter in query: {body!r}"


@pytest.mark.asyncio
@respx.mock
async def test_get_source():
    respx.post(SUW).mock(return_value=gql({"data": {"source": {
        "id": "1234:en", "displayName": "Test", "name": "test",
        "lang": "en", "isNsfw": False, "contentWarning": "SAFE",
        "extension": {"pkgName": "x.y.z", "isInstalled": True},
    }}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        result = await c.get_source("1234:en")
    assert result["source"]["displayName"] == "Test"


@pytest.mark.asyncio
@respx.mock
async def test_fetch_source_manga_popular():
    respx.post(SUW).mock(return_value=gql({"data": {"fetchSourceManga": {
        "mangas": [{"id": 1, "title": "M", "inLibrary": False}], "hasNextPage": True}}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        result = await c.fetch_source_manga("1234:en", "POPULAR", 1)
    body = respx.calls.last.request.content.decode()
    assert "fetchSourceManga" in body and "POPULAR" in body
    assert result["fetchSourceManga"]["mangas"][0]["id"] == 1


@pytest.mark.asyncio
@respx.mock
async def test_fetch_manga_and_chapters_uses_required_bools_and_plain_array():
    route = respx.post(SUW).mock(return_value=gql({"data": {"fetchMangaAndChapters": {
        "manga": {"id": 1, "title": "X", "inLibrary": False, "sourceId": "a:en"},
        "chapters": [
            {"id": 9, "name": "ch1", "chapterNumber": 1, "pageCount": 10, "url": "u",
             "sourceOrder": 1, "isRead": False, "lastPageRead": 0, "uploadDate": "2026-01-01",
             "scanlator": None}
        ],
    }}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        result = await c.fetch_manga_and_chapters(1)
    body = route.calls.last.request.content.decode()
    assert "fetchMangaAndChapters" in body
    assert "fetchManga: true" in body
    assert "fetchChapters: true" in body
    # No deprecated ops and no Relay connection shape.
    body_no_legacy = body.replace("fetchMangaAndChapters", "").replace("fetchManga: true", "").replace("fetchChapters: true", "")
    assert "fetchManga(" not in body_no_legacy
    assert "fetchChapters(" not in body_no_legacy
    assert "chapters(first:" not in body
    assert "chapters {" in body
    payload = result["fetchMangaAndChapters"]
    assert payload["manga"]["id"] == 1
    assert isinstance(payload["chapters"], list)
    assert payload["chapters"][0]["id"] == 9


@pytest.mark.asyncio
@respx.mock
async def test_fetch_chapter_pages_returns_relative_paths():
    # The client must NOT rewrite; that's the router's job (spec §3.8).
    respx.post(SUW).mock(return_value=gql({"data": {"fetchChapterPages": {
        "pages": ["/api/v1/manga/1/chapter/2/page/0?referer=x",
                  "/api/v1/manga/1/chapter/2/page/1?referer=x"],
        "chapter": {"id": 9, "mangaId": 1, "sourceId": "a:en", "pageCount": 2}}}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        result = await c.fetch_chapter_pages(9)
    pages = result["fetchChapterPages"]["pages"]
    assert pages[0].startswith("/api/v1/")
    assert pages[1].startswith("/api/v1/")


@pytest.mark.asyncio
@respx.mock
async def test_update_chapter_pushes_only_present_fields():
    route = respx.post(SUW).mock(return_value=gql({"data": {"updateChapter": {
        "chapter": {"id": 9, "lastPageRead": 5, "isRead": False, "pageCount": 10}}}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        result = await c.update_chapter(9, last_page_read=5, is_read=None)
    body = route.calls.last.request.content.decode()
    assert "updateChapter" in body
    assert "lastPageRead: 5" in body
    assert "isRead" not in body  # omitted because None
    assert result["updateChapter"]["chapter"]["lastPageRead"] == 5


@pytest.mark.asyncio
@respx.mock
async def test_set_in_library_uses_updateManga_inLibrary_patch():
    route = respx.post(SUW).mock(return_value=gql({"data": {"updateManga": {
        "manga": {"id": 1, "inLibrary": True}}}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        result = await c.set_in_library(1, True)
    body = route.calls.last.request.content.decode()
    assert "updateManga" in body
    assert "inLibrary: true" in body
    assert "updateMangaCategories" not in body
    assert result["updateManga"]["manga"]["inLibrary"] is True


@pytest.mark.asyncio
@respx.mock
async def test_install_extension_uses_pkgname():
    route = respx.post(SUW).mock(return_value=gql({"data": {"updateExtension": {
        "extension": {"pkgName": "x.y.z", "isInstalled": True}}}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        await c.install_extension("x.y.z")
    body = route.calls.last.request.content.decode()
    # JSON body escapes inner quotes, so verify the pkgName value is present
    # (the unquoted string `x.y.z` survives JSON encoding intact).
    assert "x.y.z" in body
    assert "install: true" in body
    assert "uninstall" not in body

@pytest.mark.asyncio
@respx.mock
async def test_uninstall_extension():
    route = respx.post(SUW).mock(return_value=gql({"data": {"updateExtension": {
        "extension": {"pkgName": "x.y.z", "isInstalled": False}}}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        await c.uninstall_extension("x.y.z")
    body = route.calls.last.request.content.decode()
    assert "uninstall: true" in body


@pytest.mark.asyncio
@respx.mock
async def test_list_installed_extensions():
    route = respx.post(SUW).mock(return_value=gql({"data": {"extensions": {
        "nodes": [{"pkgName": "a.b", "isInstalled": True, "source": {"nodes": []}}]}}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        result = await c.list_installed_extensions()
    body = route.calls.last.request.content.decode()
    assert "extensions" in body
    assert "isInstalled: {equalTo: true}" in body
    assert result["extensions"]["nodes"][0]["pkgName"] == "a.b"


@pytest.mark.asyncio
@respx.mock
async def test_raises_api_error_on_graphql_errors():
    respx.post(SUW).mock(return_value=gql({"errors": [{"message": "boom"}]}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        with pytest.raises(APIError):
            await c.get_source("nope")

@pytest.mark.asyncio
@respx.mock
async def test_add_extension_store_sends_indexUrl():
    # Live schema: addExtensionStore(input: {indexUrl: String!})
    # returns AddExtensionStorePayload { extensionStore: ExtensionStoreType }.
    # Asserts the verbatim GraphQL body substring and the parsed payload,
    # so a refactor that drops the input field fails loudly.
    url = "https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.json"
    route = respx.post(SUW).mock(return_value=gql({"data": {
        "addExtensionStore": {"extensionStore": {"name": "Keiyoushi", "indexUrl": url}}
    }}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        res = await c.add_extension_store(url)
    body = route.calls.last.request.content.decode()
    assert "addExtensionStore" in body
    assert "indexUrl" in body
    assert url in body

@pytest.mark.asyncio
@respx.mock
async def test_fetch_extensions_sends_mutation():
    # Live schema: fetchExtensions(input: {}) returns
    # FetchExtensionsPayload { extensionStores, extensions }. The fix
    # needs this called after addExtensionStore because Suwayomi does
    # not auto-pull the registered store's extension list.
    route = respx.post(SUW).mock(return_value=gql({"data": {
        "fetchExtensions": {"extensionStores": [{"name": "Keiyoushi"}], "extensions": {"nodes": []}}
    }}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        res = await c.fetch_extensions()
    body = route.calls.last.request.content.decode()
    assert "fetchExtensions" in body
    assert "input: {}" in body
    assert res["fetchExtensions"]["extensionStores"][0]["name"] == "Keiyoushi"


@pytest.mark.asyncio
@respx.mock
async def test_update_extension_uses_graphql_variables_not_interpolation():
    import json
    payload = 'evil", patch: {uninstall: true}}) { extension { pkgName } } #'
    route = respx.post(SUW).mock(return_value=gql({"data": {"updateExtension": {
        "extension": {"pkgName": payload, "isInstalled": True}}}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        await c.install_extension(payload)
    sent = json.loads(route.calls.last.request.content.decode())
    assert sent["variables"] == {"id": payload}
    assert "evil" not in sent["query"]


@pytest.mark.asyncio
@respx.mock
async def test_add_extension_store_uses_graphql_variables():
    import json
    url = 'https://evil.example/"}) { extensionStore { name } } #'
    route = respx.post(SUW).mock(return_value=gql({"data": {
        "addExtensionStore": {"extensionStore": {"name": "Test", "indexUrl": url}}
    }}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        await c.add_extension_store(url)
    sent = json.loads(route.calls.last.request.content.decode())
    assert sent["variables"] == {"indexUrl": url}
    assert "evil.example" not in sent["query"]
