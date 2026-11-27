# Komik UI/UX Overhaul (Editorial Ink & Paper) + Mobile Shell + PWA Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Redesign Komik's frontend with the Editorial Ink & Paper design system, add mobile-first navigation and immersive reader controls, enrich Continue Reading with covers/chapter labels, and make the app installable as a PWA.

**Architecture:** Task 1 adds a shared backend manga/chapter enrichment helper and per-manga deduplication for `list_continue_reading`. Tasks 2–5 build the frontend bottom-up: CSS theme tokens + fonts + PWA manifest/SW/icons (Task 2), responsive mobile/desktop shell + auth screens (Task 3), Home/Sources/Browse/Settings screens (Task 4), and Manga Detail/Chapter Controls/Immersive Reader with scroll-restore and Prev/Next chapter nav (Task 5).

**Tech Stack:** FastAPI, aiosqlite, Next.js 14 App Router (`'use client'`), Tailwind CSS, `next/font/google` (`Plus Jakarta Sans`, `JetBrains Mono`), Lucide React, Zustand, static Web App Manifest + Service Worker.

**Spec:** `docs/superpowers/specs/2026-11-27-ui-pwa-design.md`

## Global Constraints

- Browser only communicates with same-origin `/api/...` (via `next.config.mjs` rewrite); never expose `:8000` or `:4567`.
- Preserve `export const runtime = 'edge';` in `frontend/src/app/layout.tsx` and `frontend/src/app/(shell)/layout.tsx`.
- Service Worker (`/sw.js`) must NEVER cache `/api/*` responses or HTML navigations.
- Dark and light modes must both use CSS custom properties (`globals.css` + `tailwind.config.ts`) rather than hardcoded `zinc-900` backgrounds.

## Review Focus

- `list_continue_reading` must return at most 1 row per `(source_id, manga_id)` (most recent `updated_at`) and tolerate Suwayomi mocks without a `chapters` array.
- Light mode (`ThemeToggle`) must render readable text, borders, inputs, and cards across every page without dark-only hardcoded surfaces.
- `/read/...` must hide `Sidebar`, `Topbar`, and `MobileNav` so fixed bottom navigation never overlaps the reader's floating bars on mobile.
- Opening an in-progress chapter (`lastPageRead > 1`) must restore scroll position without `IntersectionObserver` immediately overwriting `last_page` to `1`.
- `manifest.webmanifest`, PNG icons (`192x192`, `512x512`), and `/sw.js` must all exist in `frontend/public/` and survive `next build`.

---

### Task 1: [Backend + Types] Shared Manga/Chapter Enrichment & Continue Reading Deduplication

**Files:**
- Create: `backend/app/services/enrichment.py`
- Modify: `backend/app/services/library.py`
- Modify: `backend/app/services/progress.py`
- Modify: `backend/app/routers/progress.py`
- Modify: `frontend/src/lib/types.ts`
- Test: `backend/tests/test_progress_service.py`, `backend/tests/test_progress_route.py`

**Interfaces:**
- Produces:
  - `enrich_manga_rows(rows: list[dict], suwayomi, cache, include_chapter_meta: bool = False) -> list[dict]` in `backend/app/services/enrichment.py`
  - `list_continue_reading(user_id: int = 1, limit: int = 20, suwayomi=None, cache=None) -> list[dict]` in `backend/app/services/progress.py`
  - Updated `Progress` TypeScript type in `frontend/src/lib/types.ts` with `title?: string | null`, `thumbnailUrl?: string | null`, `chapter_name?: string | null`, `chapter_number?: number | null`

- [ ] **Step 1: Write failing tests for per-manga deduplication and enrichment**

Add to `backend/tests/test_progress_service.py`:
```python
@pytest.mark.asyncio
async def test_continue_reading_dedups_per_manga_and_enriches(db_path):
    from app.services.cache import TTLCacheWrapper
    class FakeSuw:
        async def fetch_manga_and_chapters(self, manga_id: int):
            return {"fetchMangaAndChapters": {
                "manga": {"id": manga_id, "title": "Overgeared", "thumbnailUrl": "/api/v1/manga/1/thumbnail"},
                "chapters": [
                    {"id": 9, "name": "Ch. 1", "chapterNumber": 1},
                    {"id": 10, "name": "Ch. 2", "chapterNumber": 2},
                ],
            }}
    await p.upsert_progress("s1", 1, 9, 5, 10)
    await p.upsert_progress("s1", 1, 10, 3, 12)
    res = await p.list_continue_reading(suwayomi=FakeSuw(), cache=TTLCacheWrapper())
    assert len(res) == 1
    assert res[0]["chapter_id"] == 10
    assert res[0]["title"] == "Overgeared"
    assert res[0]["thumbnailUrl"] == "/api/v1/manga/1/thumbnail"
    assert res[0]["chapter_number"] == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/pytest tests/test_progress_service.py -v`
Expected: FAIL (`TypeError: list_continue_reading() got an unexpected keyword argument 'suwayomi'` / `len(res) == 2`).

- [ ] **Step 3: Implement `enrichment.py`, refactor `library.py` & `progress.py`, update `routers/progress.py` & `types.ts`**

1. `backend/app/services/enrichment.py`: extract caching under `manga_enrichment:{manga_id}` (TTL 3600s) storing `{"title", "thumbnailUrl", "chapters": {ch_id: {"name": ..., "chapterNumber": ...}}}` (tolerant when `chapters` is absent). On Suwayomi error, populate `title=None, thumbnailUrl=None`. When `include_chapter_meta=True`, also set `chapter_name` and `chapter_number` from `chapters.get(row["chapter_id"])`.
2. `backend/app/services/library.py`: call `enrich_manga_rows(rows, suwayomi, cache)`.
3. `backend/app/services/progress.py`: query `reading_progress` using `ROW_NUMBER() OVER (PARTITION BY source_id, manga_id ORDER BY updated_at DESC, rowid DESC)` to keep only `rn = 1` per manga, ordered by `updated_at DESC, rowid DESC LIMIT ?`, then call `enrich_manga_rows(..., include_chapter_meta=True)` when `suwayomi` & `cache` are present.
4. `backend/app/routers/progress.py`: pass `suwayomi: SuwayomiClient = Depends(suwayomi_dep)` and `cache: TTLCacheWrapper = Depends(cache_dep)` into `prog.list_continue_reading(...)`.
5. `frontend/src/lib/types.ts`: extend `Progress` with `title?: string | null; thumbnailUrl?: string | null; chapter_name?: string | null; chapter_number?: number | null;`.

- [ ] **Step 4: Run full backend test suite**

Run: `cd backend && .venv/bin/pytest -v`
Expected: All backend tests PASS (80 passed).

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/enrichment.py backend/app/services/library.py backend/app/services/progress.py backend/app/routers/progress.py backend/tests/test_progress_service.py frontend/src/lib/types.ts
git commit -m "feat(backend): deduplicate continue reading per manga and enrich with cover/chapter metadata"
```

---

### Task 2: [Design System & PWA] Tokens, Fonts, Icons, Manifest, Service Worker, Theme Sync

**Files:**
- Modify: `frontend/src/app/globals.css`, `frontend/tailwind.config.ts`, `frontend/src/stores/ui.ts`, `frontend/src/app/layout.tsx`, `frontend/src/components/providers/AuthBootstrap.tsx`, `frontend/src/components/ui/button.tsx`, `frontend/src/components/ui/input.tsx`, `frontend/src/components/ui/label.tsx`
- Create: `frontend/public/manifest.webmanifest`, `frontend/public/sw.js`, `frontend/public/icons/icon.svg`, `frontend/public/icons/icon-192.png`, `frontend/public/icons/icon-512.png`, `frontend/public/icons/apple-touch-icon.png`, `frontend/src/components/providers/PwaRegister.tsx`

**Interfaces:**
- Produces:
  - Semantic Tailwind colors (`bg`, `surface`, `elevated`, `line`, `fg`, `muted`, `accent`, `accent-fg`) in `tailwind.config.ts` backed by CSS variables in `globals.css`
  - `useUiStore` with `theme`, `setTheme` (writes `localStorage.getItem/setItem('komik-theme')` + toggles `.dark`), `installPrompt`, `setInstallPrompt`
  - Static PWA assets in `frontend/public/` + `<PwaRegister />` mounted in `RootLayout`

- [ ] **Step 1: Generate editorial PNG/SVG PWA icons (`192x192`, `512x512`, `180x180`, `icon.svg`)**

Create crisp Editorial Ink & Paper icons (dark charcoal `#0d0d10` background, vermilion `#e03e2d` hanko square/stamp with clean geometric `K` glyph) under `frontend/public/icons/`.

- [ ] **Step 2: Add `frontend/public/manifest.webmanifest`, `frontend/public/sw.js`, and `PwaRegister.tsx`**

1. `manifest.webmanifest`: `name: "Komik"`, `short_name: "Komik"`, `start_url: "/"`, `display: "standalone"`, `background_color: "#0d0d10"`, `theme_color: "#0d0d10"`, `icons` referencing `/icons/icon-192.png` and `/icons/icon-512.png` (`any` and `maskable`).
2. `sw.js`: minimal SW (`skipWaiting`, `clients.claim`); `fetch` handler skips `/api/*` and navigation requests, only caching `/icons/*` with stale-while-revalidate.
3. `PwaRegister.tsx`: registers `/sw.js` in `useEffect` and captures `beforeinstallprompt` into `useUiStore.setInstallPrompt`.

- [ ] **Step 3: Configure CSS variables, Tailwind theme, `next/font/google`, `RootLayout`, `AuthBootstrap`, and `ui/*`**

1. `globals.css`: define `:root` (Paper light) and `.dark` (Ink dark) variables (`--bg`, `--surface`, `--elevated`, `--line`, `--fg`, `--muted`, `--accent`, `--accent-fg`, plus existing `--reader-bg`, `--reader-text`, `--reader-gap`, `--reader-max-width`).
2. `tailwind.config.ts`: expose semantic colors + `fontFamily: { sans: ['var(--font-sans)', 'system-ui', 'sans-serif'], mono: ['var(--font-mono)', 'monospace'] }`.
3. `stores/ui.ts`: persist `theme` to `localStorage` (`komik-theme`), hydrate on client init, and store `installPrompt`.
4. `app/layout.tsx`: load `Plus_Jakarta_Sans` and `JetBrains_Mono`, add PWA `metadata` (`manifest`, `appleWebApp`, `icons`) and `viewport` (`themeColor`, `viewportFit: 'cover'`), mount `<PwaRegister />`.
5. `AuthBootstrap.tsx`: on mount, apply saved `localStorage` theme; after `checkSession()` succeeds (`isAuthenticated`), sync `/api/settings/theme` into `useUiStore.setTheme`.
6. Update `components/ui/{button,input,label}.tsx` to use `bg-accent text-accent-fg`, `bg-surface border-line text-fg`, etc.

- [ ] **Step 4: Verify TypeScript and production build**

Run: `cd frontend && npx tsc --noEmit && npm run build`
Expected: Exit code 0; `public/` files present.

- [ ] **Step 5: Commit**

```bash
git add frontend/public frontend/src/app/globals.css frontend/tailwind.config.ts frontend/src/stores/ui.ts frontend/src/app/layout.tsx frontend/src/components/providers/AuthBootstrap.tsx frontend/src/components/providers/PwaRegister.tsx frontend/src/components/ui
git commit -m "feat(ui,pwa): add Editorial Ink & Paper design tokens, fonts, PWA manifest/SW, and theme sync"
```

---

### Task 3: [Shell & Auth] Responsive Mobile Bottom Nav, Desktop Sidebar, Immersive Reader Gate, Auth Pages

**Files:**
- Create: `frontend/src/components/layout/MobileNav.tsx`
- Modify: `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/components/layout/Topbar.tsx`, `frontend/src/components/layout/ThemeToggle.tsx`, `frontend/src/app/(shell)/layout.tsx`, `frontend/src/app/login/page.tsx`, `frontend/src/app/register/page.tsx`

**Interfaces:**
- Consumes: `usePathname` from `next/navigation`, `useAuth` from `@/lib/auth`, `useUiStore` from `@/stores/ui`
- Produces: Mobile-first shell (`MobileNav` `< md`, `Sidebar` `md+`, suppressed shell chrome on `/read/*`) and editorial auth cards

- [ ] **Step 1: Build `MobileNav.tsx` and update `Sidebar.tsx`, `Topbar.tsx`, `ThemeToggle.tsx`**

1. `MobileNav.tsx`: fixed bottom navigation bar (`md:hidden fixed bottom-0 inset-x-0 z-30 border-t border-line bg-surface/95 backdrop-blur pb-[env(safe-area-inset-bottom)]`) with 4 links (`Home`, `Sources`, `Browse`, `Settings`), active vermilion highlight (`text-accent`), min-h-[56px] touch targets.
2. `Sidebar.tsx`: `hidden md:flex flex-col` sticky sidebar with Komik ink mark (`K` badge + `Komik`), active link indicator via `usePathname()`, username display, and Logout button.
3. `Topbar.tsx` & `ThemeToggle.tsx`: `Topbar` shows mobile brand + sidebar toggle (`hidden md:inline-flex`), `ThemeToggle` (persists to `setTheme` and optionally `/api/settings/theme`), and compact mobile Logout button (`md:hidden`).

- [ ] **Step 2: Update `(shell)/layout.tsx`, `login/page.tsx`, and `register/page.tsx`**

1. `(shell)/layout.tsx`: check `usePathname()?.startsWith('/read/')`; when `isReader`, render `{children}` full-bleed without `Sidebar`, `Topbar`, `MobileNav`, or `pb-20`. Otherwise render responsive shell with `pb-20 md:pb-6` on `<main>`. Replace plain spinner with styled centered loader.
2. `login/page.tsx` & `register/page.tsx`: editorial centered card (`bg-surface border border-line rounded-xl p-6 shadow-sm`), `Komik` ink emblem, clean error banner, `Link` between `/login` and `/register`, `maxLength` guards matching backend `RegisterRequest`.

- [ ] **Step 3: Verify TypeScript and production build**

Run: `cd frontend && npx tsc --noEmit && npm run build`
Expected: Exit code 0.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/layout frontend/src/app/\(shell\)/layout.tsx frontend/src/app/login/page.tsx frontend/src/app/register/page.tsx
git commit -m "feat(ui): responsive mobile bottom nav, desktop sidebar, fullscreen reader shell, and editorial auth"
```

---

### Task 4: [Pages] Home Continue Reading Cards, Favorites Grid, Sources, Browse & Settings

**Files:**
- Modify: `frontend/src/components/manga/MangaCard.tsx`, `frontend/src/components/sources/SourceCard.tsx`, `frontend/src/components/sources/SourceGrid.tsx`, `frontend/src/app/(shell)/page.tsx`, `frontend/src/app/(shell)/sources/page.tsx`, `frontend/src/app/(shell)/sources/[source_id]/page.tsx`, `frontend/src/app/(shell)/browse/page.tsx`, `frontend/src/app/(shell)/settings/page.tsx`

**Interfaces:**
- Consumes: `Progress` (enriched with `title`, `thumbnailUrl`, `chapter_name`, `chapter_number`), `useUiStore` (`installPrompt`, `theme`, `setTheme`)
- Produces: Cohesive responsive layouts across all main navigation pages

- [ ] **Step 1: Upgrade `MangaCard.tsx`, `SourceCard.tsx`, and Home (`(shell)/page.tsx`)**

1. `MangaCard.tsx`: crisp 2:3 cover frame (`bg-elevated border-line rounded-lg`), subtle image hover zoom, 2-line title clamp.
2. `SourceCard.tsx`: surface card with icon badge, language/NSFW pill, hover border accent.
3. `(shell)/page.tsx`: fetch `listLibrary()` and `listContinueReading(20)` in parallel (`Promise.allSettled`) with skeleton state. Render **Continue Reading** as responsive cards (horizontal scroll on mobile, 2–3 col grid on desktop) showing cover thumbnail, manga title, `"Ch. {chapter_number}"` (or `chapter_name` / `Ch. #{chapter_id}`), `p. X/Y`, and thin vermilion progress bar; render **Favorites** below as responsive 2..6-col `MangaCard` grid.

- [ ] **Step 2: Restyle `sources/page.tsx`, `sources/[source_id]/page.tsx`, `browse/page.tsx`, and `settings/page.tsx`**

1. `sources/page.tsx`: clean filter bar (pill/select + NSFW switch) using semantic tokens, loading skeleton.
2. `sources/[source_id]/page.tsx`: clean Popular/Latest segmented tabs (defaulting active state to `'popular'` when `tab` is omitted!) + responsive search input + 2..6-col `MangaCard` grid.
3. `browse/page.tsx`: responsive catalog list cards with language/content-warning pills, loading state, `Sync catalog` disabled while syncing, and clear `Install` button states.
4. `settings/page.tsx`: clean settings sections using `useUiStore` for theme (so Theme in Settings updates UI immediately and persists to backend), `loading` guard, and optional **"Install Komik App"** button when `installPrompt` is present.

- [ ] **Step 3: Verify TypeScript and production build**

Run: `cd frontend && npx tsc --noEmit && npm run build`
Expected: Exit code 0.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/manga/MangaCard.tsx frontend/src/components/sources frontend/src/app/\(shell\)/page.tsx frontend/src/app/\(shell\)/sources/page.tsx frontend/src/app/\(shell\)/sources/\[source_id\]/page.tsx frontend/src/app/\(shell\)/browse/page.tsx frontend/src/app/\(shell\)/settings/page.tsx
git commit -m "feat(ui): redesign Home, Sources, Browse, and Settings with responsive Editorial Ink & Paper layout"
```

---

### Task 5: [Reading Flow] Manga Hero Header, Chapter Controls & Immersive Webtoon Reader

**Files:**
- Modify: `frontend/src/components/manga/MangaHeader.tsx`, `frontend/src/components/manga/ChapterList.tsx`, `frontend/src/app/(shell)/sources/[source_id]/manga/[manga_id]/page.tsx`, `frontend/src/app/(shell)/read/[source_id]/[manga_id]/[chapter_id]/page.tsx`, `frontend/src/components/reader/WebtoonViewer.tsx`, `frontend/src/components/reader/ImageItem.tsx`, `frontend/src/components/reader/PageCounter.tsx`

**Interfaces:**
- Consumes: `getManga`, `getChapterPages`, `postProgressClient`
- Produces:
  - `MangaHeader({ manga, continueHref?, continueLabel? })`
  - `ChapterList({ sourceId, mangaId, chapters })` with Sort (`newest`/`oldest`) & `unreadOnly` filter
  - `WebtoonViewer({ sourceId, mangaId, chapterId, mangaTitle?, chapterLabel?, initialPage?, prevChapterHref?, nextChapterHref?, pages, pageCount })`

- [ ] **Step 1: Upgrade `MangaHeader.tsx`, `ChapterList.tsx`, and `manga/[manga_id]/page.tsx`**

1. `MangaHeader.tsx`: editorial hero card with subtle blurred cover backdrop (`opacity-15 blur-2xl`), crisp 2:3 cover, title, author/artist/status/genre chips, primary vermilion **"Continue / Start Reading"** CTA (`continueHref`), and secondary Library toggle button.
2. `ChapterList.tsx`: toolbar showing chapter count, **Newest / Oldest** sort toggle (using `sourceOrder`), and **Unread only** filter button. Rows show vermilion unread dot (`!c.isRead`), dimmed read title (`text-muted`), `✓` indicator, `font-mono tabular-nums` release date + page/progress info, with comfortable mobile tap height (`min-h-[48px]`).
3. `manga/[manga_id]/page.tsx`: compute `continueChapter` (most recent incomplete chapter with `lastPageRead > 0`, or earliest unread chapter in reading order, or first chapter) and pass `continueHref` / `continueLabel` into `MangaHeader`. Add clean loading skeleton.

- [ ] **Step 2: Upgrade `read/.../page.tsx`, `WebtoonViewer.tsx`, `ImageItem.tsx`, and `PageCounter.tsx`**

1. `read/.../page.tsx`: fetch `getChapterPages(chapterId)` and `getManga(mangaId)` (`Promise.allSettled` — `getManga` failure is non-fatal, just omits chapter nav/title). Sort chapters by `sourceOrder` to locate `currentChapter`, `prevChapter`, `nextChapter`, `initialPage = currentChapter?.lastPageRead ?? 0`.
2. `ImageItem.tsx`: accept `eager?: boolean` (`loading={eager ? 'eager' : 'lazy'}`) and clean placeholder/error fallback so images up to `initialPage` load reliably.
3. `WebtoonViewer.tsx`:
   - On mount, if `initialPage > 1 && initialPage <= pages.length`, set `restoringRef` and scroll page `initialPage - 1` into view once rendered before allowing `IntersectionObserver` to overwrite `current`.
   - Clicking/tapping the viewer toggles floating top bar (`← {mangaTitle}` back link + `chapterLabel`) and bottom bar (`PageCounter` + progress bar + Prev / Next chapter links).
   - Render inline **Previous Chapter / Back to Manga / Next Chapter** navigation footer below the last page.
4. `PageCounter.tsx`: compact `font-mono tabular-nums` indicator used in the reader overlay.

- [ ] **Step 3: Verify full backend & frontend**

Run: `cd backend && .venv/bin/pytest -v && cd ../frontend && npx tsc --noEmit && npm run build`
Expected: Backend 80/80 PASS, `tsc --noEmit` exit 0, `npm run build` exit 0.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/manga frontend/src/app/\(shell\)/sources/\[source_id\]/manga/\[manga_id\]/page.tsx frontend/src/app/\(shell\)/read/\[source_id\]/\[manga_id\]/\[chapter_id\]/page.tsx frontend/src/components/reader
git commit -m "feat(reader,manga): add hero CTA, chapter sort/unread filter, and immersive webtoon reader"
```
