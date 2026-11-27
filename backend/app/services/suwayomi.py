from __future__ import annotations
from typing import Any
import httpx
from app.errors import APIError


class SuwayomiClient:
    def __init__(self, api_url: str, http: httpx.AsyncClient):
        self.api_url = api_url
        self.http = http

    async def _exec(self, query: str, variables: dict[str, Any] | None = None) -> dict:
        r = await self.http.post(
            self.api_url, json={"query": query, "variables": variables or {}}
        )
        r.raise_for_status()
        body = r.json()
        if body.get("errors"):
            raise APIError(
                code="upstream_error",
                message=str(body["errors"][0].get("message", "graphql error")),
                status_code=502,
            )
        return body["data"]

    async def list_sources(self, lang: list[str] | None = None, nsfw: bool | None = None) -> dict:
        # Only filter at the GraphQL layer is NSFW. Language filtering is
        # intentionally Python-side (see Task 3 interface comment) because
        # SourceConditionInput.lang is a scalar String and SourceFilterInput.lang
        # is a StringFilterInput without a top-level `in: [...]` shorthand.
        # `lang` is NOT selected here either; callers (services/sources.py) read
        # it from the encoded `id` ("{sourceId}:{lang}") if they need it.
        filter_lines: list[str] = []
        if nsfw is False:
            filter_lines.append("contentWarning: {equalTo: SAFE}")
        filter_str = ", ".join(filter_lines)
        q = f"""
        query {{
          sources(
            first: 200
            {", filter: {{" + filter_str + "}}" if filter_str else ""}
          ) {{
            nodes {{
              id displayName name iconUrl homeUrl
              isNsfw contentWarning isConfigurable
              extension {{ pkgName name versionName isInstalled }}
            }}
          }}
        }}
        """
        return await self._exec(q)

    async def get_source(self, source_id: str) -> dict:
        q = """
        query($id: LongString!) {
          source(id: $id) {
            id displayName name iconUrl homeUrl
            isNsfw contentWarning isConfigurable
            extension { pkgName name versionName isInstalled }
            filters { ... on SelectFilter { name default values } }
          }
        }
        """
        return await self._exec(q, {"id": source_id})

    async def fetch_source_manga(
        self, source: str, type_: str, page: int, query: str | None = None
    ) -> dict:
        q = """
        mutation($input: FetchSourceMangaInput!) {
          fetchSourceManga(input: $input) {
            mangas { id title thumbnailUrl sourceId inLibrary artist author status genre }
            hasNextPage
          }
        }
        """
        inp: dict[str, Any] = {"source": source, "type": type_, "page": page}
        if query:
            inp["query"] = query
        return await self._exec(q, {"input": inp})

    async def fetch_manga_and_chapters(self, manga_id: int) -> dict:
        # fetchManga and fetchChapters are REQUIRED booleans.
        # Payload has manga: MangaType! and chapters: [ChapterType!]! (plain array).
        # The input literal is embedded in the query string (not passed as a
        # GraphQL variable) so the request body contains the literal
        # `fetchManga: true` / `fetchChapters: true` substrings, which the
        # test contract verifies directly.
        q = f"""
        mutation {{
          fetchMangaAndChapters(input: {{id: {manga_id}, fetchManga: true, fetchChapters: true}}) {{
            manga {{
              id title thumbnailUrl sourceId description
              artist author status genre inLibrary
            }}
            chapters {{
              id name chapterNumber uploadDate pageCount
              lastPageRead scanlator url sourceOrder
            }}
          }}
        }}
        """
        return await self._exec(q)

    async def fetch_chapter_pages(self, chapter_id: int) -> dict:
        # Returns the raw Suwayomi response untouched. Each `pages[i]` is
        # a Suwayomi-relative path; the chapter ROUTER (not this client)
        # rewrites them to app-owned /api/chapter/.../page/i URLs.
        # `ChapterType` has no `sourceId` field (verified against live
        # __schema); the read page already has the sourceId from its URL.
        q = """
        mutation($input: FetchChapterPagesInput!) {
          fetchChapterPages(input: $input) {
            pages
            chapter { id mangaId pageCount }
          }
        }
        """
        return await self._exec(q, {"input": {"chapterId": chapter_id}})

    async def update_chapter(
        self,
        chapter_id: int,
        last_page_read: int | None,
        is_read: bool | None,
    ) -> dict:
        # Build the patch literal directly so only present fields appear in the
        # request body. Embedded in the query (not as a variable) so the
        # `lastPageRead: 5` substring is observable in the body.
        patch_parts: list[str] = []
        if last_page_read is not None:
            patch_parts.append(f"lastPageRead: {last_page_read}")
        if is_read is not None:
            patch_parts.append(f"isRead: {'true' if is_read else 'false'}")
        patch_str = ", ".join(patch_parts)
        q = f"""
        mutation {{
          updateChapter(input: {{id: {chapter_id}, patch: {{{patch_str}}}}}) {{
            chapter {{ id lastPageRead pageCount }}
          }}
        }}
        """
        return await self._exec(q)

    async def set_in_library(self, manga_id: int, in_library: bool) -> dict:
        # UpdateMangaPatchInput.inLibrary is nullable (Boolean). We always
        # pass an explicit value when toggling. Embedded in the query so the
        # `inLibrary: true` / `inLibrary: false` substring is observable.
        val = "true" if in_library else "false"
        q = f"""
        mutation {{
          updateManga(input: {{id: {manga_id}, patch: {{inLibrary: {val}}}}}) {{
            manga {{ id inLibrary }}
          }}
        }}
        """
        return await self._exec(q)

    async def list_installed_extensions(self) -> dict:
        q = """
        query {
          extensions(filter: {isInstalled: {equalTo: true}}, first: 500) {
            nodes {
              pkgName name versionName
              isInstalled hasUpdate iconUrl contentWarning
              source { nodes { id name displayName isNsfw } }
            }
          }
        }
        """
        return await self._exec(q)

    async def install_extension(self, pkg_name: str) -> dict:
        return await self._update_extension_patch(pkg_name, install=True)

    async def uninstall_extension(self, pkg_name: str) -> dict:
        return await self._update_extension_patch(pkg_name, uninstall=True)

    async def _update_extension_patch(
        self, pkg_name: str, install: bool = False, uninstall: bool = False
    ) -> dict:
        field = "install: true" if install else "uninstall: true"
        q = f"""
        mutation($id: String!) {{
          updateExtension(input: {{id: $id, patch: {{{field}}}}}) {{
            extension {{ pkgName isInstalled hasUpdate }}
          }}
        }}
        """
        return await self._exec(q, {"id": pkg_name})

    async def add_extension_store(self, index_url: str) -> dict:
        # Live schema (Suwayomi v2.x): addExtensionStore(input: {indexUrl})
        # returns AddExtensionStorePayload { extensionStore: ExtensionStoreType }.
        # Idempotent at the upstream: Suwayomi returns the existing store
        # when the same indexUrl is registered again.
        q = """
        mutation($indexUrl: String!) {
          addExtensionStore(input: {indexUrl: $indexUrl}) {
            extensionStore { name indexUrl }
          }
        }
        """
        return await self._exec(q, {"indexUrl": index_url})

    async def fetch_extensions(self) -> dict:
        # After registering a store, Suwayomi does not auto-pull its
        # extension list; the first install attempt would still see
        # `{extension: null}` until something calls fetchExtensions. Live
        # schema: fetchExtensions(input: {}) returns
        # FetchExtensionsPayload { extensionStores: [ExtensionStoreType!]!,
        # extensions: [ExtensionType!]! } — plain lists, NOT connections.
        q = """
        mutation {
          fetchExtensions(input: {}) {
            extensionStores { name }
            extensions { pkgName }
          }
        }
        """
        return await self._exec(q)
