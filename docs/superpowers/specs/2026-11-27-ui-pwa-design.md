# Komik UI/UX Overhaul (Editorial Ink & Paper) + Mobile Shell + PWA — Design Spec

Date: 2026-11-27

## 1. Intent & Why

Komik's backend (auth, per-user library/progress, Suwayomi proxy, chapter release dates) is functional, but the frontend currently looks like unstyled MVP scaffolding: hardcoded `zinc-800/900` backgrounds (broken in light mode), generic `blue-600` auth buttons, no mobile navigation bar (the desktop `w-56` sidebar squeezes mobile viewports), bare text `"Resume chapter 12345"` on Home, no sort/unread filter or primary "Continue Reading" CTA on manga pages, no chapter navigation inside the reader, and no PWA installability.

The goal is a focused, **anti-slop** redesign that feels like a deliberate print-inspired manga/webtoon reader on both desktop and mobile phones, installable as a PWA.

## 2. Goals, Non-Goals & Anti-Goals

**Goals:**
- **Editorial Ink & Paper visual system (Option A):** Warm charcoal dark mode (`#0d0d10`), warm paper light mode (`#f6f4ef`), crisp 1px hairline borders, `Plus Jakarta Sans` + `JetBrains Mono` (`tabular-nums`) via `next/font/google`, and one disciplined vermilion ink accent (`#e03e2d`) for primary CTAs and unread dots.
- **Mobile-first responsive shell & UX:** Fixed bottom navigation bar on `< md` (`Home`, `Sources`, `Browse`, `Settings`) with safe-area bottom inset, compact Topbar, touch targets >= 44px, collapsible Sidebar on `md+`, and responsive grids/headers across all pages.
- **PWA installability:** `manifest.webmanifest`, PNG icons (`192x192`, `512x512`, `180x180` Apple touch icon) + SVG icon, Apple/theme-color viewport metadata, and a safe Service Worker (`/sw.js`) that registers cleanly and never caches authenticated `/api/*` JSON or session-gated HTML.
- **High-impact reading UX upgrades:**
  - Enriched **Continue Reading** cards on Home (cover thumbnail, manga title, page progress bar, resume link).
  - **Manga Detail & Chapter List:** blurred cover hero header, primary **Continue / Start Reading** CTA, chapter **Sort (Newest / Oldest)** and **Unread only** filter, unread vermilion dot + dimmed read rows.
  - **Reader:** tap/click-to-toggle floating top bar (Back to Manga + Chapter title) and bottom bar (progress bar + page indicator + **Prev / Next Chapter** navigation).
  - **Theme sync:** `ThemeToggle` and `SettingsPage` both drive `useUiStore` + `/api/settings/theme`, hydrated on app bootstrap.

**Non-Goals:**
- Offline chapter/image caching in the Service Worker (images remain online-streamed via `/api/chapter/{id}/page/{i}`).
- Push notifications, custom categories, or paged (non-webtoon) reader modes.

**Anti-Goals (Anti-Slop):**
- No generic purple/blue neon gradients, glassmorphic cards, floating pill clutter, or gratuitous animations.
- No breaking the same-origin `/api/*` network boundary (`next.config.mjs` rewrite) or Cloudflare Pages `edge` runtime constraints.

## 3. Approaches Considered

1. **Pure frontend CSS/component reskin only:** Leaves Continue Reading as raw `"Resume chapter 12345"` without manga titles/covers, and leaves Reader without Prev/Next chapter navigation. *Rejected:* misses the biggest daily-use UX wins.
2. **Editorial Ink & Paper + thin backend Continue Reading enrichment + safe static PWA (Chosen):** Adds one small shared enrichment helper in backend `services/library.py` / `services/progress.py` (reusing the existing 1h `manga_enrichment:{id}` cache) so Home Continue Reading cards show covers and titles, keeps all UI tokens in Tailwind + CSS variables (`globals.css`), and uses a static `public/manifest.webmanifest` + minimal `public/sw.js` compatible with both `next start` and Cloudflare Pages (`next-on-pages`).
3. **Full `next-pwa` / Workbox build plugin:** Adds webpack/build-time complexity that conflicts with `next-on-pages` edge builds. *Rejected:* unnecessary for an installable online PWA.

## 4. Architecture & Design Decisions

### 4.1 Design Tokens & Typography (`globals.css`, `tailwind.config.ts`, `app/layout.tsx`)
- Load `Plus_Jakarta_Sans` (`--font-sans`) and `JetBrains_Mono` (`--font-mono`) via `next/font/google` in `app/layout.tsx`.
- Define semantic CSS custom properties in `:root` (light — Paper `#f6f4ef`, card `#ffffff`, border `#e4e0d8`, text `#141416`, muted `#6b6860`, accent `#d63626`) and `.dark` (Ink — bg `#0d0d10`, card `#151519`, elevated `#1c1c22`, border `#27272f`, text `#f2f0eb`, muted `#928f87`, accent `#e03e2d`).
- Map tokens in `tailwind.config.ts` (`bg`, `surface`, `elevated`, `line`, `fg`, `muted`, `accent`) so all components support dark & light themes automatically.

### 4.2 Responsive App Shell & Theme Bootstrap (`(shell)/layout.tsx`, `Sidebar.tsx`, `Topbar.tsx`, `MobileNav.tsx`, `AuthBootstrap.tsx`)
- **Desktop (`md:` and up):** Collapsible left `Sidebar` (`w-56` / `w-16`) with active route highlight (`usePathname()`), logged-in username display, and Logout button.
- **Mobile (`< md`):** Hide left sidebar; render sticky `Topbar` (`h-14`, `Komik` ink mark + `ThemeToggle` + compact Logout icon) and fixed `MobileNav` bottom bar (`Home`, `Sources`, `Browse`, `Settings`) with `pb-[env(safe-area-inset-bottom)]` and `main` bottom padding (`pb-20 md:pb-0`) so content is never covered.
- **Immersive Reader chrome (Design Call):** Inside `(shell)/layout.tsx`, when `pathname.startsWith('/read/')`, suppress `Sidebar`, `Topbar`, `MobileNav`, and `pb-20` so the Reader gets full viewport width/height without colliding with fixed mobile bottom bars.
- **Theme sync:** `AuthBootstrap` (when authenticated) reads `/api/settings/theme` and syncs `useUiStore.setTheme(...)` + `localStorage('komik-theme')` fallback so theme persists cleanly without flash.

### 4.3 Backend Continue Reading Enrichment (`services/library.py`, `routers/progress.py`, `services/progress.py`)
- Extract `enrich_manga_rows(rows, suwayomi, cache)` shared by `list_library` and `list_continue_reading` (using the existing `manga_enrichment:{manga_id}` cache key, TTL 1h, swallowing per-row Suwayomi errors gracefully).
- **Chapter label & deduplication (Design Calls):**
  - Extend `manga_enrichment:{manga_id}` to also store `"chapters": {chapter_id: {"name": ..., "chapterNumber": ...}}` when `fetchMangaAndChapters` returns `chapters` (falling back gracefully when `chapters` is omitted in mocks), so `list_continue_reading` populates `title`, `thumbnailUrl`, `chapter_name`, and `chapter_number` with zero DB migrations and zero extra Suwayomi calls.
  - Deduplicate `list_continue_reading` to at most **one latest row per `(source_id, manga_id)`** (via `ROW_NUMBER() OVER (PARTITION BY source_id, manga_id ORDER BY updated_at DESC)` — preserves `test_progress_service.py` while preventing one series from flooding Home with 20 cards).
- `GET /api/progress/continue` passes `suwayomi` and `cache` to `prog.list_continue_reading(...)`, keeping all existing fields backwards-compatible.

### 4.4 Pages & Reading Flow
- **Home (`(shell)/page.tsx`):** Fetch `listLibrary()` and `listContinueReading(20)` in parallel (`Promise.allSettled`). Render **Continue Reading** as horizontal-scroll/grid cards with cover thumbnail, manga title, `"Ch. {number}"` (falling back to `chapter_name` / `Ch. #{chapter_id}`) + `"p. X/Y"`, and thin vermilion progress bar; render **Favorites** as a 2:3 cover grid (`grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6`).
- **Sources & Browse (`sources/page.tsx`, `sources/[source_id]/page.tsx`, `browse/page.tsx`):** Responsive grids/lists, clear pill filters, skeleton placeholders while loading, and clean inline errors.
- **Manga Detail (`manga/[manga_id]/page.tsx`, `MangaHeader.tsx`, `ChapterList.tsx`):**
  - Hero header with subtle blurred cover backdrop, crisp 2:3 cover, author/status/genre chips, Library toggle button, and primary vermilion **"Continue Ch. …"** / **"Start Reading"** button (computes target chapter: most recently read incomplete chapter, or next unread chapter, or first chapter).
  - Chapter list controls: **Sort** (`Newest` / `Oldest` by `sourceOrder`) and **Unread only** toggle; each row shows unread vermilion dot (`!isRead`), title (dimmed when `isRead`), `✓` badge, release date (`font-mono`), and page count / partial progress (`p. X/Y`).
- **Reader (`read/[source_id]/[manga_id]/[chapter_id]/page.tsx`, `WebtoonViewer.tsx`, `PageCounter.tsx`):**
  - Fetch `getChapterPages(chapterId)` and `getManga(mangaId)` in parallel so the reader knows the manga title, current chapter label, `lastPageRead`, and Prev/Next chapter IDs.
  - **Initial scroll restore (Design Call):** When `lastPageRead > 1` (and `< pageCount`), eager-load images up to `lastPageRead` and scroll to page `lastPageRead - 1` once mounted, suppressing `IntersectionObserver` overwrites until the initial scroll settles.
  - Tap/click on the reader canvas toggles an unobtrusive floating top bar (`← Manga`, chapter title) and bottom bar (`current / total` + thin progress bar + Prev/Next chapter navigation).
  - At the bottom of the chapter, render inline **Previous Chapter / Back to Manga / Next Chapter** buttons so mobile readers never get stranded after the last page.
- **Login, Register & Settings (`login/page.tsx`, `register/page.tsx`, `settings/page.tsx`, `ui/*`):**
  - Editorial centered cards using theme tokens and vermilion primary `Button`.
  - `SettingsPage` syncs theme via `useUiStore` + `setSetting`, adds `loading` guard and optional PWA "Install Komik App" button when `beforeinstallprompt` is available.

### 4.5 PWA Setup (`frontend/public/`, `app/layout.tsx`, `components/providers/PwaRegister.tsx`)
- `frontend/public/manifest.webmanifest`: `name: "Komik"`, `short_name: "Komik"`, `start_url: "/"`, `display: "standalone"`, `background_color: "#0d0d10"`, `theme_color: "#0d0d10"`, `icons` (`192x192`, `512x512` PNG `any` + `maskable`).
- Generate crisp editorial PNG icons (`192x192`, `512x512`, `180x180`) + `icon.svg` under `frontend/public/icons/`.
- `frontend/public/sw.js`: minimal Service Worker (`install` -> `skipWaiting`, `activate` -> `clients.claim`, `fetch` -> pass-through network for `/api/*` and HTML navigations; cache-first/stale-while-revalidate only for `/icons/*` so deploys never serve stale bundles or leak auth state).
- `PwaRegister.tsx` registers `/sw.js` in `useEffect` and stores `beforeinstallprompt` in a tiny Zustand/client state for an optional Install button.
