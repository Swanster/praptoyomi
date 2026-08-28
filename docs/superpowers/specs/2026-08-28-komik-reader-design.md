# Design: Komik Reader Web Application

> **Status:** Approved 2026-08-28. Replaces DESIGN.md (kept for history).
> **Scope:** MVP end-to-end: browse source → see manga → see chapters → read (webtoon).
> **Authoritative references:**
> - Suwayomi GraphQL schema: `docs/superpowers/specs/suwayomi-schema.graphql` (snapshot of `Suwayomi-VUI/main/schema.graphql`).
> - Keiyoushi catalog: `https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.json`.

---

## 0. Reality Check (read this first)

The original `DESIGN.md` assumed we could scrape Keiyoushi sources by writing per-site Python scrapers. That assumption is wrong:

- Keiyoushi extensions are Android `.apk` files (Kotlin) that depend on `eu.kanade.tachiyomi.*` Android runtime. They **cannot** run on a standard JVM.
- Tachidesk has been **rebranded to Suwayomi-Server** (Java 17+). It is the canonical runtime for these extensions and exposes a GraphQL API.
- Goal "1.000+ sources" (PRD §6) is reachable **only by delegating to Suwayomi**, not by hand-writing scrapers.

**This design therefore treats Suwayomi-Server as a non-negotiable dependency** and limits our code to: thin proxy + personal state + custom UI.

---

## 1. System Architecture

```
+------------------------------------------------------------------+
|                     Browser (localhost:3000)                      |
|  Next.js 14 App Router: Browse → Source → Manga → Chapter → Read  |
+--------+----------------------------------------------+----------+
         |                                              |
         | REST/JSON                                    | <img src=...>
         v                                              v
+--------+-------------------------------+   +---------+-----------+
|       FastAPI Backend (port 8000)      |   | Suwayomi-Server     |
|                                        |   | (port 4567, Docker) |
|  +-------------------+   +-----------+ |   |                     |
|  | Proxy Client      |   | State     | |   | Keiyoushi           |
|  | (httpx async) ────┼──>│ aiosqlite │ |   | extensions (.apk)   |
|  |   GraphQL → Suwa  │   │  + WAL    | |   | loaded at startup   |
|  +---------+---------+   +-----------+ |   +----------+----------+
|            |                           |              ^
|  +---------v--------+                  |              |
|  | cache (cachetools|                 |  GraphQL     |
|  | TTLCache, 6h)    |                  |  proxy       |
|  +------------------+                  |              |
|                                        +--------------+
+--------+-------------------------------+
         |
         v
+--------+----------+
| data/komik.db     | (SQLite, WAL mode)
+-------------------+
```

**Service startup:** `docker compose up` brings up Suwayomi (4567), FastAPI (8000), and Next.js dev (3000). `docker-compose.yml` is the source of truth for orchestration.

**Network boundary:** browser only ever talks to `localhost:3000`. Next.js talks to FastAPI `8000`. FastAPI talks to Suwayomi `4567` over the Docker internal network. The browser **never** talks to Suwayomi directly.

---

## 2. Data Model (SQLite, WAL)

Cached/derived state only. Authoritative data lives in Suwayomi.

```sql
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- Catalog rows from keiyoushi/repo/index.json. NOT the same as Suwayomi's
-- installed extensions. Refreshed daily or on POST /api/catalog/sync.
CREATE TABLE keiyoushi_extensions (
    pkg_name TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    lang TEXT NOT NULL,
    version TEXT NOT NULL,
    nsfw INTEGER NOT NULL DEFAULT 0,
    icon_url TEXT,
    repo_url TEXT,
    raw_json TEXT,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Sub-sources exposed by a single Keiyoushi extension (one APK can have many
-- per-language sources). We keep this for the "Install more" picker only.
CREATE TABLE keiyoushi_sources (
    id TEXT NOT NULL,                    -- e.g. "7013711208481753851" (Suwayomi-style id)
    pkg_name TEXT NOT NULL,              -- FK to keiyoushi_extensions.pkg_name
    name TEXT NOT NULL,
    lang TEXT NOT NULL,
    nsfw INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (pkg_name, id),
    FOREIGN KEY (pkg_name) REFERENCES keiyoushi_extensions(pkg_name) ON DELETE CASCADE
);

-- Mirror of Suwayomi's currently installed SourceType rows. Refreshed every
-- 6 h from Query.sources(filter: {isInstalled: true}). NO is_enabled column:
-- Suwayomi has no enable/disable concept for sources. If a source is gone, it
-- was uninstalled; this row is removed on next refresh.
CREATE TABLE sources (
    id TEXT PRIMARY KEY,                  -- SourceType.id (LongString)
    pkg_name TEXT NOT NULL,               -- SourceType.extension.pkgName
    display_name TEXT NOT NULL,
    name TEXT NOT NULL,
    lang TEXT NOT NULL,
    icon_url TEXT,
    home_url TEXT,                        -- SourceType.homeUrl
    is_nsfw INTEGER NOT NULL DEFAULT 0,   -- SourceType.contentWarning != NONE
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- One per category (we only use the default + a single "Favorites" category).
CREATE TABLE categories (
    id INTEGER PRIMARY KEY,               -- Suwayomi CategoryType.id
    name TEXT NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0,
    order_idx INTEGER NOT NULL DEFAULT 0
);

-- Library membership (which manga are in which category).
CREATE TABLE library_manga (
    source_id TEXT NOT NULL,              -- SourceType.id
    manga_id INTEGER NOT NULL,            -- MangaType.id
    category_id INTEGER NOT NULL,
    added_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source_id, manga_id, category_id),
    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE
);

-- Personal reading progress. We PUSH this to Suwayomi (updateChapter) but also
-- keep a local copy for fast Home/Continue-Reading rendering.
CREATE TABLE reading_progress (
    source_id TEXT NOT NULL,
    manga_id INTEGER NOT NULL,
    chapter_id INTEGER NOT NULL,
    last_page INTEGER NOT NULL DEFAULT 0,
    page_count INTEGER NOT NULL DEFAULT 0,
    is_completed INTEGER NOT NULL DEFAULT 0,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source_id, manga_id)
);

-- App-level settings (NOT to be confused with Suwayomi's settings type).
CREATE TABLE app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
-- Keys: theme (dark|light), nsfw_enabled (0|1), reader_max_width_px (int),
--       reader_gap_px (int), sources_lang_filter (csv: "id,en,all")

CREATE INDEX idx_ke_sources_pkg ON keiyoushi_sources(pkg_name);
CREATE INDEX idx_ke_sources_lang ON keiyoushi_sources(lang, nsfw);
CREATE INDEX idx_sources_lang_nsfw ON sources(lang, is_nsfw);
CREATE INDEX idx_library_added ON library_manga(added_at DESC);
CREATE INDEX idx_progress_updated ON reading_progress(updated_at DESC);
```

**Why this shape:**
- All Suwayomi IDs are stored **as Suwayomi gives them** (no remapping). `source_id` is a `LongString`; `manga_id`/`chapter_id` are `Int`.
- We do not duplicate manga metadata (title, author, description). That is fetched on demand from Suwayomi via `Query.manga(id)`.
- Single-user: no `user_id` columns.
- Keiyoushi catalog rows are **separate** from installed `sources`. They exist only to populate the "Install more" picker.

---

## 3. Suwayomi Integration (verified against schema)

Source of truth: `docs/superpowers/specs/suwayomi-schema.graphql`. **All operations below are verified to exist with the exact field names shown.** Schema version is the `main` branch of Suwayomi-VUI as of 2026-08-28; the server's `/api/graphql` introspection is the runtime check.

### 3.1 GraphQL operations we call

| Purpose | Operation | Key fields |
|---|---|---|
| List installed sources | `Query.sources(filter: {isInstalled: true}, first)` | `nodes { id, displayName, name, lang, iconUrl, homeUrl, isNsfw, contentWarning, isConfigurable, extension { pkgName, name, versionName, isInstalled } }` |
| Single source | `Query.source(id: LongString!)` | same + `filters`, `preferences` |
| Browse popular | `Mutation.fetchSourceManga(input:{source: LongString!, type:POPULAR, page: Int!})` | `mangas { id, title, thumbnailUrl, sourceId, inLibrary, ... }`, `hasNextPage` |
| Browse latest | `fetchSourceManga(input:{source, type:LATEST, page})` | (only if `SourceType.supportsLatest`) |
| Search | `fetchSourceManga(input:{source, type:SEARCH, page, query})` | |
| Manga + chapters | `Mutation.fetchMangaAndChapters(input:{id: Int!})` (**not** deprecated `fetchManga`/`fetchChapters`) | `manga { ... }`, `chapters { nodes { id, name, chapterNumber, uploadDate, pageCount, isRead, lastPageRead, scanlator, url } }` |
| Chapter pages | `Mutation.fetchChapterPages(input:{chapterId: Int!, format?: String})` | `pages: [String!]`, `chapter { id, mangaId, sourceId }` |
| Push progress | `Mutation.updateChapter(input:{id: Int!, patch: UpdateChapterPatchInput!})` | `chapter { ... }`. Patch fields: `{lastPageRead, isRead, isBookmarked}` |
| List installed extensions | `Query.extensions(filter: {isInstalled: true}, first)` | `nodes { pkgName, name, lang, versionName, isInstalled, hasUpdate, source { nodes { id, lang, ... } } }` |
| Install extension | `Mutation.updateExtension(input:{id: String!, patch: {install: Boolean, uninstall: Boolean, update: Boolean}})` | `id` here is `pkgName`; set `patch.install = true` |
| Uninstall extension | `updateExtension(input:{id: pkgName, patch: {uninstall: true}})` | removes the APK and all derived sources |
| Add a Suwayomi extension store | `Mutation.addExtensionStore(input:{indexUrl})` (optional, one-time setup) | |

**There is no enable/disable concept in Suwayomi.** `UpdateExtensionPatchInput` only allows `{install, uninstall, update}`. `ExtensionType` exposes `isInstalled` (not `isEnabled`); `SourceType` exposes no enabled flag. To "remove" a source from the user's view: uninstall the whole extension APK (which removes all of its sub-sources). To make a previously-installed source visible again: install the APK.

### 3.2 Three ID spaces (do not conflate)

| ID | Type | Where it comes from | Used for |
|---|---|---|---|
| `pkg_name` | `String` | Keiyoushi catalog / `ExtensionType.pkgName` | "Install more" picker; `updateExtension.id` |
| `source_id` | `LongString` | `SourceType.id` (assigned by Suwayomi) | All browse/read URLs in our API |
| `manga_id` | `Int` | `MangaType.id` | Manga detail URL; library entries; progress FK |
| `chapter_id` | `Int` | `ChapterType.id` | Chapter pages URL; progress FK; `updateChapter.id` |

- A single Keiyoushi extension APK exposes **one `SourceType` per language it supports**. The same `pkg_name` can therefore map to many `source_id` values, one per `lang`.
- Our `sources` table mirrors this: many rows with the same `pkg_name`, each with its own `source_id`.
- Our API routes take `source_id` (LongString) in path params, **never** `pkg_name`. The "Install" button is the only place `pkg_name` is used; that POSTs to `/api/extensions/{pkg_name}/install`.

### 3.3 Caching strategy

Three layers managed in `backend/app/services/cache.py`:

| Layer | Backend | TTL | Invalidation |
|---|---|---|---|
| In-process LRU | `cachetools.TTLCache(maxsize=512)` | per-endpoint | TTL expiry |
| HTTP client | `httpx.AsyncClient` (no HTTP cache, connection pool) | – | – |
| Suwayomi internal | Suwayomi caches upstream | – | – |

Per-endpoint TTLs:

| Endpoint | TTL | Reason |
|---|---|---|
| `GET /api/sources` | 6 h | Source list rarely changes |
| `GET /api/sources/{id}` | 1 h | Filters can change after extension update |
| `GET /api/sources/{id}/popular?page=N` | 6 h | Popular lists rotate slowly |
| `GET /api/sources/{id}/search?q=...` | 0 (no cache) | User-driven, must be fresh |
| `GET /api/manga/{id}` | 1 h | Metadata after fetch |
| `GET /api/chapter/{id}/pages` | 30 min | CDN URLs may rotate |

**No Redis for MVP.** Single-user + localhost; in-process cache suffices. If/when multi-user, add Redis at the FastAPI layer without changing the API surface.

### 3.4 Image proxy — SSRF-hardened

Even on localhost, an unrestricted `/api/proxy/image?url=...` is an open-proxy / SSRF risk: any browser user (or fetched resource) could coerce our server to fetch `http://127.0.0.1:8000/api/...`, internal Docker IPs, or `file://`-style URLs. We restrict the proxy:

- **Scheme allowlist:** `https` only. Reject `http`, `ftp`, `data`, `file`, `gopher`, etc.
- **Host allowlist:** only hosts we have actually seen returned by Suwayomi (Komiku, MangaDex, etc.) plus an explicit `proxy.allowed_extra_hosts` list in config. Reject everything else with `400 Bad Proxy Target`.
- **DNS pre-resolution:** resolve the hostname to a list of IPs **before** the request. Reject if any IP is in `127.0.0.0/8`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.0.0/16`, `::1/128`, `fc00::/7`, or `0.0.0.0`. This blocks DNS-rebinding and intranet probing.
- **No redirects:** disable `httpx` redirect following. If a 3xx arrives, return the upstream's status to the client without following. (Keiyoushi CDNs occasionally redirect; if needed, allow a single redirect that is re-validated through the same allowlist.)
- **Size cap:** abort if `Content-Length` > 50 MB, or if the chunked stream exceeds 50 MB.
- **Headers:** forward `User-Agent` (random desktop pool) and `Referer` (from query param, also allowlisted by host) only. Strip cookies, auth headers, and `X-Forwarded-*`.
- **Response cache:** `Cache-Control: public, max-age=86400, immutable`. Image content does not change.

**For 90%+ of sources the proxy is unnecessary** — Suwayomi returns CDN URLs that browsers fetch directly with no Referer needed. The proxy is the fallback. Our reader component chooses `<img src={url}>` directly by default, and falls back to `/api/proxy/image?url=...&referer=...` only when the image fails to load (one retry).

### 3.5 Catalog sync (Keiyoushi)

- `keiyoushi/repo/index.json` is a list of 1.000+ extensions with `pkg`, `name`, `lang`, `version`, `apk`, `baseUrl`, `nsfw`, `icon`, `sources[]` (each sub-source has its own `id`, `name`, `lang`).
- We **do not** auto-install. Sync flow:
  1. `POST /api/catalog/sync` → fetch `index.json`, upsert into `keiyoushi_extensions` and `keiyoushi_sources` (display only).
  2. The user-facing source grid at `/sources` is rendered from `sources` (the mirror of Suwayomi's installed `SourceType` rows), NOT from `keiyoushi_sources`.
  3. The "Install more" page (`/browse`) is rendered from `keiyoushi_sources` ∖ `sources` (extensions available on Keiyoushi but not yet installed locally). Clicking "Install" calls `POST /api/extensions/{pkg_name}/install`.
- The `sources` mirror is refreshed every 6 h, and immediately after any install/uninstall call.

---

## 4. FastAPI HTTP API (prefix `/api`)

| Method | Path | Suwayomi op | Cache |
|---|---|---|---|
| GET | `/sources?lang=id,en&nsfw=0` | `Query.sources` | 6 h |
| GET | `/sources/{source_id}` | `Query.source` | 1 h |
| GET | `/sources/{source_id}/popular?page=1` | `fetchSourceManga POPULAR` | 6 h |
| GET | `/sources/{source_id}/latest?page=1` | `fetchSourceManga LATEST` | 6 h |
| GET | `/sources/{source_id}/search?q=&page=1` | `fetchSourceManga SEARCH` | none |
| GET | `/manga/{manga_id}` | `fetchMangaAndChapters` | 1 h |
| GET | `/chapter/{chapter_id}/pages` | `fetchChapterPages` | 30 min |
| POST | `/progress` | `updateChapter` (push) + SQLite (cache) | – |
| GET | `/library` | SQLite | – |
| POST | `/library/{source_id}/{manga_id}` | `updateMangaCategories` | – |
| DELETE | `/library/{source_id}/{manga_id}` | same | – |
| GET | `/continue-reading?limit=20` | SQLite | – |
| GET/PUT | `/settings/{key}` | SQLite | – |
| GET | `/browse?q=&lang=&nsfw=0` | SQLite (Keiyoushi catalog ∖ installed) | 24 h |
| POST | `/catalog/sync` | fetches `keiyoushi/repo/index.json` | – |
| POST | `/extensions/{pkg_name}/install` | `updateExtension(id: pkgName, patch: {install: true})` | invalidates `/sources` |
| POST | `/extensions/{pkg_name}/uninstall` | `updateExtension(id: pkgName, patch: {uninstall: true})` | invalidates `/sources` |
| GET | `/proxy/image?url=&referer=` | SSRF-hardened upstream fetch | 24 h |
| GET | `/health` | `{"ok": true}` | – |

**No `/extensions/{pkg}/toggle` endpoint** — there is no toggle in Suwayomi. To remove a source, the user uninstalls the whole extension APK.

**Error model:** `{"error": {"code": "string", "message": "string"}}` with appropriate 4xx/5xx. Stack traces never leak to clients (FastAPI `debug=False`).

**CORS:** allow `http://localhost:3000` only. Production deployment is out of scope for MVP.

---

## 5. Frontend (Next.js 14)

### 5.1 Routes (App Router)

```
app/
├── layout.tsx              # Sidebar (collapsible), ThemeProvider, QueryClient
├── page.tsx                # Home: Continue Reading + Jump-back-in
├── sources/
│   ├── page.tsx            # Installed sources grid; lang + nsfw filters
│   └── [source_id]/
│       ├── page.tsx        # Source explorer: Popular / Latest / Search tabs
│       └── manga/[manga_id]/
│           └── page.tsx    # Manga detail: cover, synopsis, chapter list
├── read/[source_id]/[manga_id]/[chapter_id]/
│   └── page.tsx            # Webtoon reader (vertical scroll, infinite pages)
├── library/
│   └── page.tsx            # Favorites grid
├── browse/
│   └── page.tsx            # Keiyoushi catalog ∖ installed; "Install" buttons
└── settings/
    └── page.tsx            # NSFW toggle, theme, reader width/gap
```

### 5.2 State management

- **TanStack Query v5** for all `/api/*` data. Defaults: `staleTime: 5 min`, `gcTime: 30 min`.
- **Server state** (library, progress, settings): TanStack Query with optimistic updates; on success, invalidate relevant keys.
- **UI state** (theme, sidebar collapse, reader scroll position): one small Zustand store (`stores/ui.ts`).

### 5.3 Webtoon reader

- Single centered column, `max-width: var(--reader-max-width)` (default 800 px).
- Each page image uses `IntersectionObserver` to lazy-load; placeholder skeleton is theme-aware.
- Floating page counter at bottom-right, visible 1 s after scroll stops.
- Four-quadrant tap zones:
  - Left / right halves → scroll 1 viewport
  - Top / bottom quarters → toggle header/footer
- Keyboard: `Space` / `PageDown` = next viewport, `Esc` = exit reader.
- Save progress: POST `/api/progress` debounced 5 s, plus on `visibilitychange` and on unmount.
- Image source: direct CDN URL by default. On `<img onError>`, retry through `/api/proxy/image`.

### 5.4 Theming

- Default dark; respects `prefers-color-scheme`; toggle in settings, persisted to `app_settings.theme`.
- Tailwind `darkMode: 'class'`. CSS vars `--reader-bg`, `--reader-text`, `--reader-gap` applied to `<body>`.

### 5.5 NSFW

- Default off. `app_settings.nsfw_enabled = 0`.
- FastAPI filters `contentWarning != NONE` out of `/sources` and `keiyoushi_sources` when flag is off.

---

## 6. Directory Structure

```
/home/swanster/projects/komik/
├── DESIGN.md                                    # kept for history
├── prd.md                                       # kept for history
├── docker-compose.yml                           # suwayomi + backend + frontend
├── .env.example
├── README.md
├── docs/superpowers/specs/
│   ├── 2026-08-28-komik-reader-design.md        # this file
│   └── suwayomi-schema.graphql                  # pinned schema snapshot
├── data/                                        # gitignored
│   └── komik.db
├── backend/
│   ├── pyproject.toml                           # uv-managed
│   ├── Dockerfile
│   ├── app/
│   │   ├── main.py                              # FastAPI app, CORS, lifespan, route mount
│   │   ├── config.py                            # pydantic-settings
│   │   ├── deps.py                              # request-scoped DB + http + cache deps
│   │   ├── db/
│   │   │   ├── session.py                       # aiosqlite connection, WAL pragma
│   │   │   └── schema.sql                       # DDL (idempotent)
│   │   ├── schemas/                             # pydantic request/response
│   │   │   ├── sources.py
│   │   │   ├── manga.py
│   │   │   ├── chapters.py
│   │   │   ├── library.py
│   │   │   ├── progress.py
│   │   │   ├── settings.py
│   │   │   └── extensions.py
│   │   ├── services/
│   │   │   ├── suwayomi.py                      # GraphQL client (httpx), typed wrappers
│   │   │   ├── catalog.py                       # keiyoushi index.json sync
│   │   │   ├── cache.py                         # TTLCache + key builder
│   │   │   ├── proxy.py                         # SSRF-hardened image stream
│   │   │   ├── progress.py                      # local + push to Suwayomi
│   │   │   ├── library.py                       # categories + manga assignment
│   │   │   ├── extensions.py                    # install/uninstall wrappers
│   │   │   └── settings.py
│   │   ├── routers/
│   │   │   ├── sources.py
│   │   │   ├── manga.py
│   │   │   ├── chapter.py
│   │   │   ├── library.py
│   │   │   ├── progress.py
│   │   │   ├── settings.py
│   │   │   ├── extensions.py
│   │   │   ├── catalog.py
│   │   │   └── proxy.py
│   │   └── errors.py                            # typed API error envelope
│   └── tests/
│       ├── conftest.py
│       ├── test_catalog_sync.py
│       ├── test_suwayomi_client.py              # respx mocks; verifies field selections
│       ├── test_sources_routes.py
│       ├── test_manga_routes.py
│       ├── test_chapter_pages_route.py
│       ├── test_progress_route.py
│       ├── test_library_route.py
│       ├── test_settings_route.py
│       ├── test_extensions_install.py           # install/uninstall → updateExtension
│       ├── test_proxy_ssrf.py                   # CRITICAL: blocks private IPs, bad schemes
│       └── test_cache.py
└── frontend/
    ├── package.json
    ├── next.config.mjs
    ├── tailwind.config.ts
    ├── tsconfig.json
    ├── Dockerfile
    ├── src/
    │   ├── app/                                 # see §5.1
    │   ├── components/
    │   │   ├── ui/                              # shadcn primitives
    │   │   ├── layout/                          # Sidebar, Topbar, ThemeToggle
    │   │   ├── reader/                          # WebtoonViewer, ImageItem, PageCounter
    │   │   ├── manga/                           # MangaCard, ChapterList, MangaHeader
    │   │   └── sources/                         # SourceCard, SourceGrid
    │   ├── lib/
    │   │   ├── api.ts                           # typed fetch wrapper for /api
    │   │   ├── types.ts
    │   │   └── utils.ts
    │   ├── stores/
    │   │   └── ui.ts                            # zustand
    │   └── hooks/
    │       ├── useDebounce.ts
    │       └── useIntersection.ts
    └── public/
```

---

## 7. Dependencies

**Backend** (`pyproject.toml`):
- `fastapi`, `uvicorn[standard]`, `aiosqlite`, `httpx`, `pydantic`, `pydantic-settings`, `cachetools`, `ipaddress` (stdlib), `pytest`, `pytest-asyncio`, `respx`.

**Frontend** (`package.json`):
- `next@14`, `react@18`, `typescript@5`, `tailwindcss@3`, `@tanstack/react-query@5`, `zustand`, `lucide-react`, `clsx`, `tailwind-merge`.
- shadcn primitives: `button`, `card`, `input`, `dialog`, `dropdown-menu`, `switch`, `tabs`, `skeleton`, `toast`.

**Infra** (`docker-compose.yml`):
- `ghcr.io/suwayomi/suwayomi-server:latest` (JRE 17+ bundled). Port 4567. Volume mount for extension cache so installs persist.
- Backend: Python 3.12-slim.
- Frontend: Node 20-alpine + dev server (production build is a later phase, out of MVP scope).

---

## 8. Verification

### 8.1 Backend tests (pytest + httpx + respx)

Each test defends an observable contract:

- `test_catalog_sync` — fetch `index.json` (mocked), upsert into `keiyoushi_*`; assert 1.000+ extensions after sync.
- `test_suwayomi_client` — typed wrappers send the **exact** GraphQL operations from §3.1 with the right field selections.
- `test_sources_routes` — `/api/sources` returns Suwayomi response verbatim; cache hit on second call; NSFW filter honored.
- `test_manga_routes` — `/api/manga/{id}` uses `fetchMangaAndChapters` (not deprecated `fetchManga`/`fetchChapters`).
- `test_chapter_pages_route` — `/api/chapter/{id}/pages` returns `pages: [String!]`; pages cached 30 min.
- `test_progress_route` — POST writes to SQLite AND pushes to Suwayomi `updateChapter`; `is_completed` flips at `lastPage == pageCount`.
- `test_library_route` — POST/DELETE updates both local SQLite and Suwayomi category assignment.
- `test_settings_route` — get/set NSFW flag; subsequent `/sources` request filters accordingly.
- `test_extensions_install` — `POST /api/extensions/{pkg}/install` sends `updateExtension(id: pkg, patch: {install: true})`; `uninstall` sends `{uninstall: true}`; `sources` cache invalidated afterward. **No `/toggle` endpoint exists.**
- `test_proxy_ssrf` — **CRITICAL**:
  - rejects `http://`, `file://`, `ftp://`
  - rejects host not in allowlist
  - resolves `localhost` / `127.0.0.1` / `169.254.169.254` / `10.0.0.0/8` and blocks
  - does not follow redirects (`follow_redirects=False`)
  - aborts when `Content-Length` > 50 MB
- `test_cache` — TTL expiry (fake timer); key collision when query params reordered.

### 8.2 Frontend verification (browser tool, no unit tests for MVP)

End-to-end smoke after `docker compose up`:

1. Open `http://localhost:3000/sources`. Confirm at least one Suwayomi-installed source renders.
2. Click a source → `/sources/{id}` → switch to "Popular" tab → grid loads.
3. Click a manga → detail page with chapter list.
4. Click chapter → reader page → scroll → images appear.
5. Background the tab 30 s → reopen → click "Continue Reading" on home → land on last chapter at last page.
6. `/browse` → search for a Keiyoushi extension not yet installed → click "Install" → toast → eventually source appears in `/sources` (Suwayomi's install is async; may take 5–30 s).
7. Settings → toggle NSFW on → reload `/sources` → NSFW sources appear.

If any of the seven fails, the MVP is not done.

---

## 9. Out of Scope (MVP)

- Multi-user / authentication
- Public deployment / HTTPS / domain
- Paged (single/double page) reader — webtoon only
- Offline reading / downloads
- Tracker integrations (AniList, MAL)
- Backup / restore (Suwayomi has its own)
- Mobile native apps
- **Per-source enable/disable** (not supported by Suwayomi; uninstall is the only way to remove a source)

These are explicitly deferred. The PRD's success metrics in §6 are still satisfied for MVP because the *infrastructure* is in place to add them later without rewriting the core.

---

## 10. Risks

| Risk | Mitigation |
|---|---|
| Suwayomi schema drift | Pin schema snapshot in `docs/superpowers/specs/suwayomi-schema.graphql`; on server upgrade, re-run introspection and diff. Tests fail loudly if a field disappears. |
| SSRF via image proxy | Allowlist + DNS pre-resolution + no-redirects. Covered by `test_proxy_ssrf`. |
| Stale data after extension install/uninstall | 6 h cache TTL on `/sources`; explicit invalidation in `extensions.py` service after every install/uninstall call. |
| Suwayomi restart loses local install state | Mount Suwayomi's data dir as a Docker volume. |
| Keiyoushi `index.json` shape change | Catalog sync tested with a recorded fixture (`tests/fixtures/keiyoushi_index.json`); schema validated at sync time. |
| User expects a "disable source" toggle we don't ship | Settings UI does not show one; uninstalling is documented in the "Manage extensions" page with a confirmation dialog. |
