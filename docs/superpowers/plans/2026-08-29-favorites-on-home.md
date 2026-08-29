# Favorites on Home Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Surface the existing `library_manga` table as a thumbnail grid on the home page, and remove the now-redundant `/library` page.

**Architecture:** Backend `GET /api/library` enriches each row with `title` and `thumbnailUrl` from Suwayomi's `fetchMangaAndChapters`, cached for 1h per manga id (key prefix `manga_enriched`). Per-entry Suwayomi failures fall back to nulls. Frontend home renders a new "Favorites" section above "Continue Reading" using the existing `MangaCard`. The `/library` page and its sidebar entry are deleted.

**Tech Stack:** FastAPI (Python 3.12), aiosqlite, Next.js 14 app router (server components), React 18, Tailwind CSS, TypeScript, respx + pytest (backend tests).

## Global Constraints

- Backend `app/services/library.py` is **already the home of `list_library()`**; do not create a new service file.
- All new code matches existing patterns: `TTLCacheWrapper` for caching, `cache.make_key("manga_enriched", {"id": mid})` (1h TTL), `cache.invalidate_prefix("manga")` on add/remove.
- No DB schema change. `library_manga(source_id, manga_id, added_at)` stays as-is.
- The frontend `Manga` type at `frontend/src/lib/types.ts` requires `id: number; title: string; thumbnailUrl: string|null; sourceId: string; inLibrary: boolean;`. Synthesized favorites must satisfy all of these (use `title ?? ""`).
- The existing `MangaCard` at `frontend/src/components/manga/MangaCard.tsx` accepts `{ sourceId: string; manga: Manga }` and renders the thumbnail + title. Re-use it unchanged.
- `import 'server-only'` is required on `frontend/src/lib/api.ts` (already in place). Don't break that.
- `librar` sidebar entry lives at `frontend/src/components/layout/Sidebar.tsx` (link to `/library` with `BookMarked` icon — verify exact import name before deleting).
- Do not run `docker compose up` during tasks; backend pytest exercises everything. After all tasks pass, rebuild + restart once at the end.

---

## Task 1: Backend — list_library() enrichment

**Files:**
- Modify: `backend/app/services/library.py` (replace the existing `list_library()` function body)
- Test: `backend/tests/test_library_service.py` (add new tests at the end; keep existing tests)

**Interfaces:**
- Consumes: existing `TTLCacheWrapper` (in `app.services.cache`), `SuwayomiClient` with method `fetch_manga_and_chapters(manga_id: int) -> dict` returning `{"fetchMangaAndChapters": {"manga": {title, thumbnailUrl, ...}}}`.
- Produces: `list_library(suwayomi, cache) -> list[dict]` where each dict has keys `source_id`, `manga_id`, `added_at`, `title` (`str|None`), `thumbnailUrl` (`str|None`).

The current signature `list_library()` takes no args. The new signature requires the cache and suwayomi. The router (Task 2) will be updated to pass them.

- [ ] **Step 1: Add the failing tests for the enriched list_library**

Add these three tests to `backend/tests/test_library_service.py` at the end of the file (after the existing `test_list_returns_all_rows`):

```python
class _FakeSuwayomiWithManga:
    def __init__(self, by_id: dict[int, dict]):
        self._by_id = by_id
        self.calls: list[int] = []

    async def fetch_manga_and_chapters(self, manga_id: int) -> dict:
        self.calls.append(manga_id)
        m = self._by_id[manga_id]
        return {"fetchMangaAndChapters": {"manga": {
            "id": manga_id, "title": m["title"], "thumbnailUrl": m["thumbnail_url"],
            "sourceId": "a:en",
        }}}

    async def set_in_library(self, manga_id, in_library):
        return {"updateManga": {"manga": {"id": manga_id, "inLibrary": in_library}}}


@pytest.mark.asyncio
async def test_list_library_enriches_with_title_and_thumb(db_path):
    from app.services.cache import TTLCacheWrapper
    sw = _FakeSuwayomiWithManga({1: {"title": "Solo Leveling", "thumbnail_url": "/thumb/1.png"}})
    await lib.add_to_library("a:en", 1, sw)
    rows = await lib.list_library(suwayomi=sw, cache=TTLCacheWrapper())
    assert len(rows) == 1
    assert rows[0]["source_id"] == "a:en"
    assert rows[0]["manga_id"] == 1
    assert rows[0]["title"] == "Solo Leveling"
    assert rows[0]["thumbnailUrl"] == "/thumb/1.png"


@pytest.mark.asyncio
async def test_list_library_swallows_suwayomi_errors_per_row(db_path):
    from app.services.cache import TTLCacheWrapper
    class _Partial(SuwayomiLike):
        async def fetch_manga_and_chapters(self, manga_id):
            if manga_id == 1:
                raise RuntimeError("boom")
            return {"fetchMangaAndChapters": {"manga": {
                "id": manga_id, "title": "OK", "thumbnailUrl": "/t/2",
                "sourceId": "a:en",
            }}}
        async def set_in_library(self, manga_id, in_library):
            return {"updateManga": {"manga": {"id": manga_id, "inLibrary": in_library}}}
    sw = _Partial()
    await lib.add_to_library("a:en", 1, sw)
    await lib.add_to_library("a:en", 2, sw)
    rows = await lib.list_library(suwayomi=sw, cache=TTLCacheWrapper())
    by_mid = {r["manga_id"]: r for r in rows}
    assert by_mid[1]["title"] is None and by_mid[1]["thumbnailUrl"] is None
    assert by_mid[2]["title"] == "OK" and by_mid[2]["thumbnailUrl"] == "/t/2"
```

Note: replace the `class _Partial(SuwayomiLike):` line with a plain class definition (no base class needed) — the spec's intent is "this class has both methods". The cleaner form is:

```python
class _Partial:
    async def fetch_manga_and_chapters(self, manga_id):
        if manga_id == 1:
            raise RuntimeError("boom")
        return {"fetchMangaAndChapters": {"manga": {
            "id": manga_id, "title": "OK", "thumbnailUrl": "/t/2",
            "sourceId": "a:en",
        }}}
    async def set_in_library(self, manga_id, in_library):
        return {"updateManga": {"manga": {"id": manga_id, "inLibrary": in_library}}}
```

Add one more test for the cache-hit behavior:

```python
@pytest.mark.asyncio
async def test_list_library_uses_cache_for_repeat_calls(db_path):
    from app.services.cache import TTLCacheWrapper
    sw = _FakeSuwayomiWithManga({1: {"title": "A", "thumbnail_url": "/1"}})
    await lib.add_to_library("a:en", 1, sw)
    cache = TTLCacheWrapper()
    await lib.list_library(suwayomi=sw, cache=cache)
    calls_after_first = list(sw.calls)
    await lib.list_library(suwayomi=sw, cache=cache)
    assert sw.calls == calls_after_first
```

- [ ] **Step 2: Run the new tests to verify they fail**

Run: `cd /home/swanster/projects/komik/backend && .venv/bin/pytest tests/test_library_service.py -v`
Expected: 3 new tests FAIL (the first with "TypeError: list_library() got an unexpected keyword argument 'suwayomi'" or similar; the others with the same).

- [ ] **Step 3: Implement list_library() enrichment in `backend/app/services/library.py`**

Replace the current `list_library()` (lines 28-34) with:

```python
async def list_library(suwayomi, cache) -> list[dict]:
    """Return all library_manga rows, each enriched with title and
    thumbnailUrl from Suwayomi. Per-row Suwayomi failures fall back to
    nulls; the endpoint never fails for one bad manga. Cached for 1h
    per manga id under the `manga_enriched` prefix so a home-page hit
    doesn't fan out to Suwayomi on every navigation."""
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT source_id, manga_id, added_at FROM library_manga ORDER BY added_at DESC"
        )
        rows = [dict(r) for r in await cur.fetchall()]

    out: list[dict] = []
    for row in rows:
        mid = row["manga_id"]
        key = cache.make_key("manga_enriched", {"id": mid})
        cached = cache.get(key)
        if cached is not None:
            title, thumb = cached["title"], cached["thumbnailUrl"]
        else:
            title = thumb = None
            try:
                data = await suwayomi.fetch_manga_and_chapters(mid)
                manga = (data.get("fetchMangaAndChapters") or {}).get("manga") or {}
                title = manga.get("title")
                thumb = manga.get("thumbnailUrl")
                cache.set(key, {"title": title, "thumbnailUrl": thumb}, ttl_seconds=3600)
            except Exception:
                # Per-row swallow: a single Suwayomi failure must not
                # blank the whole home page.
                pass
        out.append({
            "source_id": row["source_id"],
            "manga_id": mid,
            "added_at": row["added_at"],
            "title": title,
            "thumbnailUrl": thumb,
        })
    return out
```

- [ ] **Step 4: Run the new tests; verify they pass**

Run: `cd /home/swanster/projects/komik/backend && .venv/bin/pytest tests/test_library_service.py -v`
Expected: 3 new tests PASS. The 4 pre-existing tests in this file also still PASS.

- [ ] **Step 5: Verify the full backend suite still passes**

Run: `cd /home/swanster/projects/komik/backend && .venv/bin/pytest`
Expected: all green (60 + 3 new = 63).

- [ ] **Step 6: Commit**

```bash
cd /home/swanster/projects/komik
git add backend/app/services/library.py backend/tests/test_library_service.py
git commit -m "feat(library): enrich list_library with title and thumbnailUrl"
```

---

## Task 2: Backend — wire the cache + suwayomi deps into the library GET route

**Files:**
- Modify: `backend/app/routers/library.py` (line 13-15: `get_library` route)
- Test: `backend/tests/test_library_route.py` (append a new test)

**Interfaces:**
- Consumes: `cache_dep` and `suwayomi_dep` from `app.deps` (already imported in this file at lines 4-7).
- Produces: `GET /api/library` returns rows from the new `list_library(suwayomi, cache)`.

- [ ] **Step 1: Add the failing route test**

Append to `backend/tests/test_library_route.py` (after the existing `test_remove_calls_updateManga_inLibrary_false`):

```python
@pytest.mark.asyncio
@respx.mock
async def test_get_library_returns_enriched_shape():
    # Add a favorite via POST, then GET and confirm title+thumbnailUrl.
    respx.post(SUW).mock(return_value=Response(200, json={
        "data": {
            "updateManga": {"manga": {"id": 1, "inLibrary": True}},
            "fetchMangaAndChapters": {"manga": {
                "id": 1, "title": "Solo Leveling", "thumbnailUrl": "/t/1",
                "sourceId": "a:en",
            }},
        }
    }))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await ac.post("/api/library/a:en/1")
        r = await ac.get("/api/library")
        assert r.status_code == 200
        rows = r.json()
    assert len(rows) == 1
    assert rows[0]["source_id"] == "a:en"
    assert rows[0]["manga_id"] == 1
    assert rows[0]["title"] == "Solo Leveling"
    assert rows[0]["thumbnailUrl"] == "/t/1"
```

- [ ] **Step 2: Run the new test to verify it fails**

Run: `cd /home/swanster/projects/komik/backend && .venv/bin/pytest tests/test_library_route.py::test_get_library_returns_enriched_shape -v`
Expected: FAIL with "KeyError: 'title'" or similar — current GET route returns rows without the new fields.

- [ ] **Step 3: Wire cache and suwayomi into `get_library`**

In `backend/app/routers/library.py`, replace the existing `get_library` (lines 13-15):

```python
@router.get("")
async def get_library(
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> list[dict]:
    return await lib.list_library(suwayomi=suwayomi, cache=cache)
```

- [ ] **Step 4: Run the new test; verify it passes**

Run: `cd /home/swanster/projects/komik/backend && .venv/bin/pytest tests/test_library_route.py::test_get_library_returns_enriched_shape -v`
Expected: PASS.

- [ ] **Step 5: Run the full backend suite**

Run: `cd /home/swanster/projects/komik/backend && .venv/bin/pytest`
Expected: all green (now 64 = 60 + 3 from Task 1 + 1 from this task).

- [ ] **Step 6: Commit**

```bash
cd /home/swanster/projects/komik
git add backend/app/routers/library.py backend/tests/test_library_route.py
git commit -m "feat(library): pass cache and suwayomi to list_library"
```

---

## Task 3: Backend — extend the LibraryEntryOut schema

**Files:**
- Modify: `backend/app/schemas/library.py` (add `title` and `thumbnailUrl` fields)

**Interfaces:**
- The schema is referenced by the Pydantic models used in OpenAPI docs. `library.py` router currently returns `list[dict]` directly (no Pydantic response_model), so this is documentation-only and doesn't change runtime behavior. Still, keep the schema in sync so generated OpenAPI matches the actual payload.

- [ ] **Step 1: Update `backend/app/schemas/library.py`**

Replace the file content with:

```python
from pydantic import BaseModel


class LibraryEntryOut(BaseModel):
    source_id: str
    manga_id: int
    added_at: str
    title: str | None = None
    thumbnailUrl: str | None = None
```

- [ ] **Step 2: Verify the suite still passes**

Run: `cd /home/swanster/projects/komik/backend && .venv/bin/pytest`
Expected: all green (no behavioral change).

- [ ] **Step 3: Commit**

```bash
cd /home/swanster/projects/komik
git add backend/app/schemas/library.py
git commit -m "docs(schemas): add title and thumbnailUrl to LibraryEntryOut"
```

---

## Task 4: Frontend — extend LibraryEntry type

**Files:**
- Modify: `frontend/src/lib/types.ts` (line 19: `LibraryEntry` type)

**Interfaces:**
- `LibraryEntry` is the type returned by `listLibrary()` and consumed by the home page. Adding two optional fields is backward compatible.

- [ ] **Step 1: Update the type**

In `frontend/src/lib/types.ts`, replace the `LibraryEntry` line:

```ts
export type LibraryEntry = { source_id: string; manga_id: number; added_at: string; title?: string | null; thumbnailUrl?: string | null };
```

- [ ] **Step 2: Verify the frontend typecheck**

Run: `cd /home/swanster/projects/komik/frontend && npx tsc --noEmit 2>&1 | tail -20`
Expected: no new errors. (Some pre-existing errors in the project may show; this task should not add any.)

- [ ] **Step 3: Commit**

```bash
cd /home/swanster/projects/komik
git add frontend/src/lib/types.ts
git commit -m "feat(types): add title and thumbnailUrl to LibraryEntry"
```

---

## Task 5: Frontend — render Favorites section on home

**Files:**
- Modify: `frontend/src/app/(shell)/page.tsx` (add Favorites section above Continue Reading)
- Reuses (no modify): `frontend/src/components/manga/MangaCard.tsx`

**Interfaces:**
- Consumes: `listLibrary()` from `@/lib/api` (already exports a `LibraryEntry[]`).
- Produces: new "Favorites" section on the home page, rendering the existing `MangaCard` for each entry.

- [ ] **Step 1: Update the home page**

Replace the entire content of `frontend/src/app/(shell)/page.tsx` with:

```tsx
import Link from 'next/link';
import { listContinueReading, listLibrary } from '@/lib/api';
import { MangaCard } from '@/components/manga/MangaCard';
import { Compass } from 'lucide-react';
import type { Manga } from '@/lib/types';

export default async function Home() {
  let favs: Awaited<ReturnType<typeof listLibrary>> = [];
  let items: Awaited<ReturnType<typeof listContinueReading>> = [];
  try { favs = await listLibrary(); } catch { favs = []; }
  try { items = await listContinueReading(20); } catch { items = []; }
  return (
    <div className="p-6 space-y-6">
      <section>
        <h2 className="text-lg font-semibold mb-3">Favorites</h2>
        {favs.length === 0 ? (
          <div className="text-zinc-500 text-sm">
            No favorites yet. Add some from a <Link className="underline" href="/sources">manga page</Link>.
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
            {favs.map((f) => (
              <MangaCard
                key={`${f.source_id}-${f.manga_id}`}
                sourceId={f.source_id}
                manga={{
                  id: f.manga_id,
                  title: f.title ?? '',
                  thumbnailUrl: f.thumbnailUrl ?? null,
                  sourceId: f.source_id,
                  inLibrary: true,
                } as Manga}
              />
            ))}
          </div>
        )}
      </section>

      <section>
        <h2 className="text-lg font-semibold mb-3">Continue Reading</h2>
        {items.length === 0 ? (
          <div className="text-zinc-500 text-sm">
            Nothing yet. Go to <Link className="underline" href="/sources">Sources</Link>.
          </div>
        ) : (
          <ul className="space-y-1 text-sm">
            {items.map((it) => (
              <li key={`${it.source_id}-${it.manga_id}`}>
                <Link className="underline" href={`/read/${encodeURIComponent(it.source_id)}/${it.manga_id}/${it.chapter_id}`}>
                  Resume chapter {it.chapter_id} (page {it.last_page}/{it.page_count})
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section><Link href="/sources" className="inline-flex items-center gap-1 underline"><Compass size={16} /> Browse sources</Link></section>
    </div>
  );
}
```

- [ ] **Step 2: Verify the frontend typecheck**

Run: `cd /home/swanster/projects/komik/frontend && npx tsc --noEmit 2>&1 | tail -20`
Expected: no new errors related to the home page.

- [ ] **Step 3: Commit**

```bash
cd /home/swanster/projects/komik
git add frontend/src/app/\(shell\)/page.tsx
git commit -m "feat(home): render Favorites thumbnail grid"
```

---

## Task 6: Frontend — delete /library page and its sidebar entry

**Files:**
- Delete: `frontend/src/app/(shell)/library/page.tsx`
- Modify: `frontend/src/components/layout/Sidebar.tsx` (remove the `Library` link)

**Interfaces:**
- `Sidebar.tsx` currently has an array of nav entries including `{ href: '/library', label: 'Library', icon: Library }`. Remove the `Library` entry. Also remove the `Library` import from `lucide-react` if no other entry uses it.

- [ ] **Step 1: Delete the library page**

```bash
rm /home/swanster/projects/komik/frontend/src/app/\(shell\)/library/page.tsx
rmdir /home/swanster/projects/komik/frontend/src/app/\(shell\)/library 2>/dev/null || true
```

If `rmdir` fails because of other files in the directory, list and clean them up manually. The directory should only contain `page.tsx` per the project tree.

- [ ] **Step 2: Read the current Sidebar to confirm the import and entry shape**

Read: `frontend/src/components/layout/Sidebar.tsx`

Note: the file may import `Library` from `lucide-react` only for the Library nav entry. After removal, drop the import if unused.

- [ ] **Step 3: Remove the Library nav entry from Sidebar**

In `frontend/src/components/layout/Sidebar.tsx`, remove the line:

```ts
  { href: '/library', label: 'Library', icon: Library },
```

If the `Library` icon import is no longer used, also remove it from the `import { ... } from 'lucide-react'` line at the top of the file.

- [ ] **Step 4: Verify the frontend typecheck**

Run: `cd /home/swanster/projects/komik/frontend && npx tsc --noEmit 2>&1 | tail -20`
Expected: no new errors. (Removing a used icon would surface as a TS error; if the icon was only used here, the now-unused import should also be removed in Step 3.)

- [ ] **Step 5: Commit**

```bash
cd /home/swanster/projects/komik
git add -A frontend/src/app/\(shell\)/library frontend/src/components/layout/Sidebar.tsx
git commit -m "refactor(home): remove redundant /library page and sidebar entry"
```

---

## Task 7: End-to-end verification

**Files:** none modified; verification only.

- [ ] **Step 1: Rebuild the running containers**

Run: `cd /home/swanster/projects/komik && docker compose up -d --build backend frontend 2>&1 | tail -5`
Expected: both containers recreate and start.

- [ ] **Step 2: Hit the live API to confirm shape**

Run: `curl -sS -m 15 'http://localhost:3000/api/library'`
Expected: returns the existing favorite(s) (if any) with `title` and `thumbnailUrl` keys present. For example:
`[{"source_id":"...","manga_id":21,"added_at":"...","title":"Martial Peak","thumbnailUrl":"/api/v1/manga/21/thumbnail"}]`

- [ ] **Step 3: Drive the home page in a browser**

Open `http://localhost:3000/` in the browser. Verify the page now shows:
- A "Favorites" section with a thumbnail grid (cards, not text links) for any favorited manga.
- The existing "Continue Reading" text list below it.
- The "Browse sources" link at the bottom.

Then open `http://localhost:3000/library` — expect 404 (route removed). Open the Sources page and confirm the "Library" sidebar entry is gone.

- [ ] **Step 4: Final test sweep**

Run: `cd /home/swanster/projects/komik/backend && .venv/bin/pytest`
Expected: all green (64 tests).

Run: `cd /home/swanster/projects/komik/frontend && npx tsc --noEmit`
Expected: no new errors.

---

## Done criteria

- All 64 backend tests pass.
- Frontend typecheck has no new errors.
- Live home page renders the Favorites grid.
- `/library` returns 404.
- Sidebar no longer has a Library entry.
- Existing "Add to Library" / "Remove from Library" toggle on the manga page still works and reflects on home on next navigation.
