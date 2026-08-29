# Favorites on Home — Design

## Goal

The existing `library_manga` table + "Add to Library" button already records
favorited manga. Today, the user can only see them as a flat text list on
`/library`. This feature surfaces the same data as a thumbnail grid on the
home page, where it belongs, and removes the now-redundant `/library` route.

## User-visible behavior

1. **Home (`/`)** has two stacked sections, top to bottom:
   - **Favorites** — thumbnail grid of every favorited manga, most recently
     added first. Each card is a link to that manga's page
     (`/sources/{sid}/manga/{mid}`). Card shows cover (or placeholder block)
     and title.
   - **Continue Reading** — unchanged text list of recent reading progress,
     "Resume chapter X (page p/n)" links. Already shipped.
   - **Browse sources** link at the bottom. Unchanged.
2. The "Add to Library" / "Remove from Library" toggle on a manga page
   still writes to `library_manga`. After toggling, the home page reflects
   the change on the next navigation.
3. **Empty Favorites**: shows the message
   "No favorites yet. Add some from a manga page." with a link to
   `/sources`. Empty Continue Reading keeps its current message.
4. The `/library` route and its sidebar entry are removed. The `Library` link
   in the sidebar goes away.

## Architecture

No DB changes. `library_manga` already stores `(source_id, manga_id,
added_at)`. The change is:

- **Backend**: `list_library()` enriches each row with `title` and
  `thumbnailUrl` by calling `suwayomi.fetch_manga_and_chapters(manga_id)`
  per row, with results cached in the existing `TTLCacheWrapper`
  (key `manga_enriched:{manga_id}`, 1h TTL). On Suwayomi failure for one
  entry, that entry renders with `title=null, thumbnailUrl=null` (placeholder
  card) — the rest still render. Endpoint shape changes from
  `[{source_id, manga_id, added_at}]` to
  `[{source_id, manga_id, added_at, title, thumbnailUrl}]`. This is
  additive — frontend type adds the two new optional fields.
- **Frontend**:
  - `lib/types.ts`: extend `LibraryEntry` with `title?: string|null;
    thumbnailUrl?: string|null`.
  - `app/(shell)/page.tsx`: render the new "Favorites" section above
    "Continue Reading". Use the existing `MangaCard` (already takes
    `sourceId` + `Manga`); synthesize a `Manga` from each `LibraryEntry`
    with `id`, `sourceId`, `title ?? ''`, `thumbnailUrl ?? null`,
    `inLibrary: true` (so a future "remove from library" button works if
    added later). Wrap cards in a grid div with the same column classes
    as the source-detail page (`grid-cols-2 sm:grid-cols-4 lg:grid-cols-6
    gap-3`).
  - `app/(shell)/library/page.tsx` and the `Library` sidebar entry: delete.
  - `components/layout/Sidebar.tsx`: remove the `Library` link.

## Data flow

```
GET /api/library
  → list_library() in services/library.py
    → SELECT source_id, manga_id, added_at FROM library_manga ORDER BY added_at DESC
    → for each row:
        cache.get("manga_enriched:{manga_id}")
          → hit: reuse {title, thumbnailUrl}
          → miss: suwayomi.fetch_manga_and_chapters(manga_id) → extract
            manga.title, manga.thumbnailUrl, on error yield None
            cache.set(..., 1h)
    → return [{source_id, manga_id, added_at, title, thumbnailUrl}, ...]
```

## Error handling

- Suwayomi timeout/error for one manga → that entry's `title`/`thumbnailUrl`
  are null; the card renders as a placeholder. Other entries are
  unaffected. The endpoint never fails for one bad manga.
- Whole Suwayomi down → `list_library()` returns the raw rows with
  nulls for both fields; the home page renders the placeholder grid.
  The existing `try/catch` on the home page will still swallow any
  unexpected exception and render an empty home (defensive).

## Caching

`TTLCacheWrapper` already used elsewhere (e.g. `services/sources.py`).
Use `cache.make_key("manga_enriched", {"id": manga_id})`, TTL 1 hour.
Existing `invalidate_prefix("manga")` invalidation in
`routers/library.py:24,34` already covers the key prefix, so adding or
removing a favorite also evicts the cached entry. No new invalidation
plumbing.

## API contract change (additive)

`GET /api/library` response item gains two optional fields:

```ts
{ source_id: string; manga_id: number; added_at: string;
  title?: string|null; thumbnailUrl?: string|null }
```

Old clients reading the previous shape are unaffected (new fields are
optional). `schemas/library.py:LibraryEntryOut` updates to include the
two fields.

## Tests

Backend (pytest):

- `test_library_service.py::test_list_library_enriches_with_title_and_thumb`
  — mocks `fetch_manga_and_chapters` for one manga, asserts returned row
  has `title` and `thumbnailUrl` populated.
- `test_library_service.py::test_list_library_swallows_suwayomi_errors_per_row`
  — mocks `fetch_manga_and_chapters` to raise for one of two manga,
  asserts the failing row has `title=null, thumbnailUrl=null` and the
  other row is enriched.
- `test_library_service.py::test_list_library_uses_cache`
  — second call to `list_library()` does NOT call
  `fetch_manga_and_chapters` again for the same manga.
- `test_library_service.py::test_list_library_invalidates_cache_on_add`
  — adding then listing evicts the cached entry (covers the existing
  `invalidate_prefix("manga")`).
- `test_library_route.py::test_get_library_returns_enriched_shape` —
  end-to-end through FastAPI confirms the new fields are present.

Frontend: no new tests; this is purely a presentational change. Existing
type is extended, no contract change for callers.

## Files touched

- `backend/app/services/library.py` — fetch enrichment + cache
- `backend/app/schemas/library.py` — add fields
- `backend/tests/test_library_service.py` — new tests
- `backend/tests/test_library_route.py` — update shape assertion
- `frontend/src/lib/types.ts` — extend `LibraryEntry`
- `frontend/src/app/(shell)/page.tsx` — new Favorites section
- `frontend/src/app/(shell)/library/page.tsx` — delete
- `frontend/src/components/layout/Sidebar.tsx` — remove Library link

## Non-goals

- No new toggle / button (reuse existing "Add to Library" on manga page).
- No reorder / drag / categories / folders.
- No sync between Suwayomi's `inLibrary` flag and our `library_manga` if
  the user toggles it on another client. The current code writes to
  both; we're not changing that.
- No new column on `library_manga`. Denormalization is out of scope.
- No new page route. `/library` is removed entirely; the data lives on
  the home page.

## Migration

None. Existing `library_manga` rows surface as favorites on home on
next visit. Old `/library` bookmarks 404 — acceptable, single-user app,
not a public service.
