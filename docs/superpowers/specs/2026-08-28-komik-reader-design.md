# Design: Komik Reader Web Application

> **Status:** Approved 2026-08-28. Replaces DESIGN.md (kept for history).
> **Scope:** MVP end-to-end: browse source → see manga → see chapters → read (webtoon).
> **Authoritative references (verified at design time):**
> - Suwayomi GraphQL schema: `docs/superpowers/specs/suwayomi-schema.graphql` (snapshot of `Suwayomi-VUI/main/schema.graphql`).
> - Keiyoushi catalog sample: `backend/tests/fixtures/keiyoushi_index_real.json` (pinned snapshot of `keiyoushi/extensions/repo/index.json` at 2026-08-28, 1.39 MB, 1.377 extensions).

---

## 0. Reality Check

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
|  | cache (TTLCache) |                  |  GraphQL     |
|  | 6h / 1h / 30min  |                  |  proxy       |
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

-- Cached Keiyoushi catalog (extensionList.extensions). NOT the same as
-- Suwayomi's installed extensions. Refreshed daily or on POST /api/catalog/sync.
CREATE TABLE keiyoushi_extensions (
    package_name TEXT PRIMARY KEY,           -- d.extensionList.extensions[].packageName
    name TEXT NOT NULL,                      -- extension.name
    content_warning TEXT NOT NULL,           -- 'CONTENT_WARNING_SAFE' | 'CONTENT_WARNING_MIXED' | 'CONTENT_WARNING_NSFW'
    apk_url TEXT,                            -- extension.resources.apkUrl
    jar_url TEXT,                            -- extension.resources.jarUrl
    icon_url TEXT,                           -- extension.resources.iconUrl
    version_name TEXT,                       -- extension.versionName
    version_code TEXT,                       -- extension.versionCode (string in index.json)
    raw_json TEXT,                           -- full original extension object
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Sub-sources exposed by a single Keiyoushi extension (one APK can have many
-- per-language sources). Source id is a Suwayomi-style LongString generated
-- by Keiyoushi. Used only for the "Install more" picker.
CREATE TABLE keiyoushi_sources (
    id TEXT NOT NULL,                        -- extension.sources[].id (LongString)
    package_name TEXT NOT NULL,              -- FK to keiyoushi_extensions.package_name
    name TEXT NOT NULL,                      -- extension.sources[].name
    language TEXT NOT NULL,                  -- extension.sources[].language (NB: 'language', not 'lang')
    home_url TEXT,                           -- extension.sources[].homeUrl
    PRIMARY KEY (package_name, id),
    FOREIGN KEY (package_name) REFERENCES keiyoushi_extensions(package_name) ON DELETE CASCADE
);

-- Mirror of Suwayomi's currently installed SourceType rows. Refreshed every
-- 6 h from Query.sources (in-library filter is applied in Python since
-- SourceType has no isInstalled; see §3.3).
-- NO is_enabled column: SourceType has none. NSFW is contentWarning != SAFE.
CREATE TABLE sources (
    id TEXT PRIMARY KEY,                     -- SourceType.id (LongString)
    package_name TEXT NOT NULL,              -- SourceType.extension.pkgName (Suwayomi's field is pkgName, not packageName)
    display_name TEXT NOT NULL,              -- SourceType.displayName
    name TEXT NOT NULL,                      -- SourceType.name
    lang TEXT NOT NULL,                      -- SourceType.lang
    icon_url TEXT,                           -- SourceType.iconUrl
    home_url TEXT,                           -- SourceType.homeUrl
    is_nsfw INTEGER NOT NULL DEFAULT 0,      -- SourceType.contentWarning != SAFE
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- One per Suwayomi category (we use default + "Favorites").
-- NOTE: Suwayomi automatically creates a default category on first run; we
-- may not need to insert one ourselves. The "Favorites" category is created
-- lazily by the library service on first add.
CREATE TABLE categories (
    id INTEGER PRIMARY KEY,                  -- Suwayomi CategoryType.id
    name TEXT NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0,
    order_idx INTEGER NOT NULL DEFAULT 0
);

-- Local mirror of "this manga is in this user's library". Authoritative
-- source of truth for library membership is MangaType.inLibrary on Suwayomi
-- (toggled via updateManga {inLibrary: true|false}). We mirror locally so
-- the Library page and Home "Continue Reading" render without a Suwayomi
-- round-trip. We do NOT use updateMangaCategories for add/remove — that
-- mutation only assigns an existing library manga to a category.
CREATE TABLE library_manga (
    source_id TEXT NOT NULL,                 -- SourceType.id
    manga_id INTEGER NOT NULL,               -- MangaType.id
    added_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source_id, manga_id)
);

-- Personal reading progress. PUSH to Suwayomi (updateChapter) but also keep
-- a local copy for fast Home/Continue-Reading rendering.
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

-- App-level settings (NOT Suwayomi's settings type).
CREATE TABLE app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
-- Keys: theme (dark|light), nsfw_enabled (0|1), reader_max_width_px (int),
--       reader_gap_px (int), sources_lang_filter (csv: "id,en,all")

CREATE INDEX idx_ke_sources_pkg ON keiyoushi_sources(package_name);
CREATE INDEX idx_ke_sources_lang ON keiyoushi_sources(language);
CREATE INDEX idx_sources_lang_nsfw ON sources(lang, is_nsfw);
CREATE INDEX idx_library_added ON library_manga(added_at DESC);
CREATE INDEX idx_progress_updated ON reading_progress(updated_at DESC);
```

**Why this shape:**
- All Suwayomi IDs are stored **as Suwayomi gives them** (no remapping). `source_id` is a `LongString`; `manga_id`/`chapter_id` are `Int`.
- We do not duplicate manga metadata (title, author, description). Fetched on demand via `Query.manga(id)`.
- Single-user: no `user_id` columns.
- Keiyoushi catalog rows are **separate** from installed `sources`. They exist only to populate the "Install more" picker.
- `library_manga` is a simple `(source_id, manga_id)` mirror of `MangaType.inLibrary`. We do not maintain a categories table beyond the Suwayomi default + one for "Favorites" — categories are Suwayomi-side metadata; for MVP we display a single Library view.

---

## 3. Suwayomi Integration (verified against schema)

Source of truth: `docs/superpowers/specs/suwayomi-schema.graphql`. All operations and enum values below are verified to exist with the exact field names shown. Schema is `Suwayomi-VUI/main/schema.graphql` as of 2026-08-28.

### 3.1 Key types (verbatim from schema)

```graphql
enum ContentWarning { SAFE  MIXED  NSFW }

type SourceType {
  id: LongString!
  displayName: String!
  name: String!
  lang: String!
  iconUrl: String!
  homeUrl: String
  isNsfw: Boolean! @deprecated        # → contentWarning
  contentWarning: ContentWarning!
  isConfigurable: Boolean!
  extension: ExtensionType!
  filters: [Filter!]!
  preferences: [Preference!]!
  # NOTE: no isInstalled. Install state lives on ExtensionType, not SourceType.
}

type ExtensionType {
  pkgName: String!
  name: String!
  lang: String!
  versionName: String!
  versionCodeLong: LongString!
  isInstalled: Boolean!               # single source of truth for install state
  hasUpdate: Boolean!
  isObsolete: Boolean!
  contentWarning: ContentWarning!
  iconUrl: String!
  apkName: String
  apkUrl: String
  source: SourceNodeList!             # all SourceType rows derived from this APK
  extensionStore: ExtensionStoreType!
}

type MangaType {
  id: Int!
  title: String!
  thumbnailUrl: String
  sourceId: LongString!               # FK to SourceType.id
  description: String
  author: String
  artist: String
  status: MangaStatus!
  genre: [String!]!
  inLibrary: Boolean!                 # authoritative; we mirror for speed
  ...
}

type ChapterType {
  id: Int!
  mangaId: Int!
  chapterNumber: Float!
  name: String!
  pageCount: Int!
  lastPageRead: Int!
  isRead: Boolean!
  uploadDate: LongString!
  url: String!
  sourceOrder: Int!
  scanlator: String
  ...
}
```

### 3.2 GraphQL operations we call

| Purpose | Operation | Args / Key fields |
|---|---|---|
| List all known sources (any install state) | `Query.sources(first)` | `nodes { id, displayName, name, lang, iconUrl, homeUrl, isNsfw, contentWarning, isConfigurable, extension { pkgName, name, versionName, isInstalled } }`. **Note: `ExtensionType.pkgName` is the field name in the Suwayomi schema, not `packageName`.** There is no `isInstalled` filter on `SourceType`; we filter in Python after fetch (see §3.3). |
| Single source | `Query.source(id: LongString!)` | same selection as above for one id |
| Browse popular | `Mutation.fetchSourceManga(input: {source: LongString!, type: POPULAR, page: Int!})` | `mangas { id, title, thumbnailUrl, sourceId, inLibrary, artist, author, status, genre }`, `hasNextPage` |
| Browse latest | `fetchSourceManga(input: {source, type: LATEST, page})` | (only if `SourceType.supportsLatest`) |
| Search | `fetchSourceManga(input: {source, type: SEARCH, page, query})` | |
| Manga + chapters | `Mutation.fetchMangaAndChapters(input: {id: Int!, fetchManga: Boolean!, fetchChapters: Boolean!})` (**not** deprecated `fetchManga`/`fetchChapters`) | payload: `manga: MangaType!` and `chapters: [ChapterType!]!` (a **plain array**, NOT a connection). Both `fetchManga` and `fetchChapters` are required booleans on the input. We send `fetchManga: true, fetchChapters: true` to get both. |
| Chapter pages | `Mutation.fetchChapterPages(input: {chapterId: Int!, format?: String})` | `pages: [String!]`, `chapter { id, mangaId, sourceId, pageCount }` |
| Push progress | `Mutation.updateChapter(input: {id: Int!, patch: UpdateChapterPatchInput!})` | patch: `{lastPageRead?: Int, isRead?: Boolean, isBookmarked?: Boolean}` (all optional) |
| **Add/remove manga from library** | `Mutation.updateManga(input: {id: Int!, patch: {inLibrary: Boolean}})` | `manga: MangaType!`. **`UpdateMangaPatchInput.inLibrary` is nullable** (`Boolean`, not `Boolean!`). **`updateMangaCategories` is NOT used for add/remove** — it only assigns an existing library manga to a category. |
| Move manga between categories (deferred) | `Mutation.updateMangaCategories(input: {...})` | out of scope for MVP |
| List extensions (any) | `Query.extensions(condition, filter, order, first: Int, last: Int, offset: Int): ExtensionNodeList!` | `nodes { pkgName, name, lang, versionName, isInstalled, hasUpdate, contentWarning, iconUrl, source { nodes { id, lang, name, displayName, isNsfw } } }`. We pass `filter: {isInstalled: {equalTo: true}}` and `first: 500`. |
| Install / uninstall extension | `Mutation.updateExtension(input: {id: String!, patch: UpdateExtensionPatchInput!})` | `id` is the `ExtensionType.pkgName`; patch is exactly one of `{install: true}` or `{uninstall: true}` or `{update: true}`. **No enable/disable.** |
| Add a Suwayomi extension store | `Mutation.addExtensionStore(input: {indexUrl})` (optional, one-time setup) | |

### 3.3 Filtering installed sources

`SourceType` has no `isInstalled` field. To list only sources whose backing extension is installed:

- For MVP: fetch all `Query.sources` then filter in Python by `node.extension.isInstalled == true`. Suwayomi currently returns ~1.4 k `SourceType` rows; this is fine for localhost.
- For later: a nested filter on `SourceFilterInput` may exist in newer schema versions; the upstream `keiyoushi` index itself only has ~1.4 k sources total, so the unfiltered list is already the practical universe. Revisit if Suwayomi adds a `sources(filter: {extension: {isInstalled: {equalTo: true}}})` input.

### 3.4 NSFW

`SourceType.contentWarning: ContentWarning!` — one of `SAFE`, `MIXED`, `NSFW`. A source is treated as "NSFW" when `contentWarning != SAFE`. A user toggle hides everything not `SAFE`. (Keiyoushi's own index uses uppercase enum-prefixed strings like `CONTENT_WARNING_NSFW`; **these are different from Suwayomi's enum** and are not parsed into a Suwayomi-shaped field — see §3.6.)

### 3.5 Three ID spaces (do not conflate)

| ID | Type | Where from | Used for |
|---|---|---|---|
| `pkg_name` | `String` | Keiyoushi `extensions[].packageName` / Suwayomi `ExtensionType.pkgName` | "Install more" picker; `updateExtension.id` (the `id` arg of `updateExtension` is the **pkgName string**) |
| `source_id` | `LongString` | `SourceType.id` (assigned by Suwayomi) | All browse/read URLs in our API |
| `manga_id` | `Int` | `MangaType.id` | Manga detail URL; library; progress FK |
| `chapter_id` | `Int` | `ChapterType.id` | Chapter pages URL; progress FK; `updateChapter.id` |

- A single Keiyoushi extension APK exposes **one `SourceType` per language it supports**. The same `pkg_name` can therefore map to many `source_id` values, one per `lang`.
- Our `sources` table mirrors this: many rows with the same `pkg_name`, each with its own `source_id`.
- Our API routes take `source_id` (LongString) in path params, **never** `pkg_name`. The "Install" button is the only place `pkg_name` is used; that POSTs to `/api/extensions/{pkg_name}/install`.

### 3.6 Keiyoushi `index.json` shape (verified)

The real `https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.json` has this top-level shape:

```json
{
  "name": "Keiyoushi Extensions",
  "badgeLabel": "...",
  "signingKey": "...",
  "contact": "...",
  "extensionList": {
    "extensions": [
      {
        "name": "AHottie",
        "packageName": "eu.kanade.tachiyomi.extension.all.ahottie",
        "versionName": "1.6.4",
        "versionCode": "4",
        "extensionLib": "1.6",
        "contentWarning": "CONTENT_WARNING_NSFW",
        "resources": {
          "apkUrl": "https://github.com/keiyoushi/extensions/releases/download/.../tachiyomi-all.ahottie-v1.6.4.apk",
          "jarUrl": "https://github.com/keiyoushi/extensions/releases/download/.../tachiyomi-all.ahottie-v1.6.4.jar",
          "iconUrl": "https://cdn.jsdelivr.net/.../ic_launcher.png"
        },
        "sources": [
          {
            "id": "6289731484943315811",
            "name": "AHottie",
            "language": "all",
            "homeUrl": "https://ahottie.top"
          }
        ]
      }
    ]
  }
}
```

Pinned fixture: `backend/tests/fixtures/keiyoushi_index_real.json`.

Important details:
- Container is `extensionList.extensions[]`, **not** `extensions[]`.
- `packageName`, not `pkg`.
- `sources[].language`, not `sources[].lang`.
- `sources[].homeUrl` is included.
- `contentWarning` is a string, but its values use `CONTENT_WARNING_*` prefix, **not** Suwayomi's `SAFE`/`MIXED`/`NSFW`. We map: `CONTENT_WARNING_SAFE → SAFE`, `CONTENT_WARNING_MIXED → MIXED`, `CONTENT_WARNING_NSFW → NSFW`, unknown → `MIXED` (conservative).
- No `nsfw: 0/1` flag; do not look for one.

### 3.7 Caching strategy

Three layers in `backend/app/services/cache.py`:

| Layer | Backend | TTL | Invalidation |
|---|---|---|---|
| In-process LRU | `TTLCacheWrapper(maxsize=512)` | per-endpoint | TTL expiry |
| HTTP client | `httpx.AsyncClient` (connection pool, no HTTP cache) | – | – |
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
| `GET /api/catalog/browse` | 24 h | Keiyoushi catalog rotates daily |
| `GET /api/proxy/image` | 24 h | Image content does not change |

**No Redis for MVP.** Single-user + localhost; in-process cache suffices.

### 3.8 Image proxy — SSRF-hardened

Even on localhost, an unrestricted `/api/proxy/image?url=...` is an open-proxy / SSRF risk. We restrict the proxy:

- **Scheme allowlist:** `https` only. Reject `http`, `ftp`, `data`, `file`, `gopher`, etc.
- **Host allowlist:** only hosts in `proxy.allowed_extra_hosts` (config) plus hosts we have actually seen returned by Suwayomi (Komiku, MangaDex, etc.). Reject everything else with `400 Bad Proxy Target`.
- **DNS pre-resolution:** resolve the hostname to a list of IPs **before** the request. Reject if any IP is in `127.0.0.0/8`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.0.0/16`, `::1/128`, `fc00::/7`, or `0.0.0.0`. This blocks DNS-rebinding and intranet probing.
- **No redirects:** disable `httpx` redirect following. If a 3xx arrives, return the upstream's status to the client without following.
- **Size cap:** abort if `Content-Length` > 50 MB, or if the chunked stream exceeds 50 MB.
- **Headers:** forward `User-Agent` (random desktop pool) and `Referer` (from query param, host also allowlisted) only. Strip cookies, auth headers, and `X-Forwarded-*`.
- **Response cache:** `Cache-Control: public, max-age=86400, immutable`.

**For 90%+ of sources the proxy is unnecessary** — Suwayomi returns CDN URLs that browsers fetch directly. The proxy is the fallback. Our reader chooses `<img src={url}>` directly, and falls back to `/api/proxy/image?url=...&referer=...` only when the image fails to load (one retry).

### 3.9 Catalog sync (Keiyoushi)

- `keiyoushi/repo/index.json` is the catalog of 1.000+ extensions (§3.6).
- We **do not** auto-install. Sync flow:
  1. `POST /api/catalog/sync` → fetch `index.json`, parse the real shape, upsert into `keiyoushi_extensions` and `keiyoushi_sources` (display only).
  2. The user-facing source grid at `/sources` is rendered from `sources` (mirror of Suwayomi's installed `SourceType` rows).
  3. The "Install more" page (`/browse`) renders `keiyoushi_sources` ∖ `sources`. Clicking "Install" calls `POST /api/extensions/{package_name}/install`.
- The `sources` mirror refreshes every 6 h, and immediately after any install/uninstall call.

---

## 4. FastAPI HTTP API (prefix `/api`)

| Method | Path | Suwayomi op | Cache |
|---|---|---|---|
| GET | `/sources?lang=id,en&nsfw=0` | `Query.sources` (filter by `extension.isInstalled` in Python) | 6 h |
| GET | `/sources/{source_id}` | `Query.source` | 1 h |
| GET | `/sources/{source_id}/popular?page=1` | `fetchSourceManga POPULAR` | 6 h |
| GET | `/sources/{source_id}/latest?page=1` | `fetchSourceManga LATEST` | 6 h |
| GET | `/sources/{source_id}/search?q=&page=1` | `fetchSourceManga SEARCH` | none |
| GET | `/manga/{manga_id}` | `fetchMangaAndChapters` | 1 h |
| GET | `/chapter/{chapter_id}/pages` | `fetchChapterPages` | 30 min |
| POST | `/progress` | `updateChapter` (push) + SQLite (cache) | – |
| GET | `/library` | SQLite | – |
| POST | `/library/{source_id}/{manga_id}` | **`updateManga({id, patch:{inLibrary: true}})`** + SQLite mirror | invalidates `manga:{id}` |
| DELETE | `/library/{source_id}/{manga_id}` | **`updateManga({id, patch:{inLibrary: false}})`** + SQLite mirror | invalidates `manga:{id}` |
| GET | `/continue-reading?limit=20` | SQLite | – |
| GET/PUT | `/settings/{key}` | SQLite | – |
| GET | `/catalog/browse?q=&lang=&nsfw=0` | SQLite (Keiyoushi catalog ∖ installed) | 24 h |
| POST | `/catalog/sync` | fetches `keiyoushi/repo/index.json` (real shape) | – |
| POST | `/extensions/{package_name}/install` | `updateExtension(id: pkgName, patch: {install: true})` | invalidates `/sources` |
| POST | `/extensions/{package_name}/uninstall` | `updateExtension(id: pkgName, patch: {uninstall: true})` | invalidates `/sources` |
| GET | `/proxy/image?url=&referer=` | SSRF-hardened upstream fetch | 24 h |
| GET | `/health` | `{"ok": true}` | – |

**No `/extensions/{pkg}/toggle` endpoint** — there is no toggle in Suwayomi. To remove a source, the user uninstalls the whole extension APK.

**Library add/remove is `updateManga({patch:{inLibrary: …}})`, never `updateMangaCategories`.** `updateMangaCategories` is reserved for assigning a manga to a category; it does not toggle library membership.

**Error model:** `{"error": {"code": "string", "message": "string"}}` with appropriate 4xx/5xx. Stack traces never leak to clients (FastAPI `debug=False`).

**CORS:** allow `http://localhost:3000` only.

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
- FastAPI filters `contentWarning != SAFE` out of `/sources` and `keiyoushi_sources` when flag is off.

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
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── deps.py
│   │   ├── db/session.py
│   │   ├── db/schema.sql
│   │   ├── errors.py
│   │   ├── schemas/
│   │   ├── services/
│   │   │   ├── suwayomi.py
│   │   │   ├── catalog.py                       # parses real index.json shape
│   │   │   ├── cache.py
│   │   │   ├── proxy.py
│   │   │   ├── progress.py
│   │   │   ├── library.py                       # uses updateManga + SQLite mirror
│   │   │   ├── extensions.py
│   │   │   ├── settings.py
│   │   │   └── sources.py
│   │   └── routers/
│   └── tests/
│       ├── conftest.py
│       ├── fixtures/keiyoushi_index_real.json   # pinned
│       ├── test_catalog_sync.py                 # uses real fixture
│       ├── test_suwayomi_client.py
│       ├── test_sources_routes.py
│       ├── test_manga_routes.py
│       ├── test_chapter_pages_route.py
│       ├── test_progress_route.py
│       ├── test_library_route.py                # verifies updateManga + mirror
│       ├── test_settings_route.py
│       ├── test_extensions_install.py
│       ├── test_proxy_ssrf.py
│       └── test_cache.py
└── frontend/
    ├── package.json
    ├── next.config.mjs
    ├── tailwind.config.ts
    ├── tsconfig.json
    ├── Dockerfile
    ├── src/
    │   ├── app/
    │   ├── components/
    │   │   ├── ui/                              # shadcn primitives
    │   │   ├── layout/                          # Sidebar, Topbar, ThemeToggle
    │   │   ├── reader/                          # WebtoonViewer, ImageItem, PageCounter
    │   │   ├── manga/                           # MangaCard, ChapterList, MangaHeader
    │   │   ├── sources/                         # SourceCard, SourceGrid
    │   │   └── providers/QueryProvider.tsx
    │   ├── lib/api.ts
    │   ├── lib/types.ts
    │   ├── lib/utils.ts
    │   ├── stores/ui.ts
    │   └── hooks/
    └── public/
```

---

## 7. Dependencies

**Backend** (`pyproject.toml`):
- `fastapi`, `uvicorn[standard]`, `aiosqlite`, `httpx`, `pydantic`, `pydantic-settings`, `cachetools`, `pytest`, `pytest-asyncio`, `respx`.

**Frontend** (`package.json`):
- `next@14`, `react@18`, `typescript@5`, `tailwindcss@3`, `@tanstack/react-query@5`, `zustand`, `lucide-react`, `clsx`, `tailwind-merge`.

**Infra** (`docker-compose.yml`):
- `ghcr.io/suwayomi/suwayomi-server:latest` (JRE 17+ bundled). Port 4567. Volume mount for extension cache so installs persist.
- Backend: Python 3.12-slim.
- Frontend: Node 20-alpine + dev server.

---

## 8. Verification

### 8.1 Backend tests (pytest + httpx + respx)

- `test_catalog_sync` — uses pinned `keiyoushi_index_real.json`; assert 1.377+ extensions after sync; verify `packageName` (not `pkg`), `resources.apkUrl` (not `apk`), `sources[].language` (not `lang`), `sources[].homeUrl`; verify `CONTENT_WARNING_NSFW` mapped to local NSFW flag.
- `test_suwayomi_client` — verifies exact GraphQL operations from §3.2 with the right field selections; includes `set_in_library` calling `updateManga({patch:{inLibrary: ...}})`.
- `test_sources_routes` — `/api/sources` returns Suwayomi response verbatim; cache hit on second call; NSFW filter (contentWarning != SAFE) honored.
- `test_manga_routes` — uses `fetchMangaAndChapters` (not deprecated `fetchManga`/`fetchChapters`).
- `test_chapter_pages_route` — returns `pages: [String!]`; 30-min cache.
- `test_progress_route` — POST writes to SQLite AND pushes to Suwayomi `updateChapter`; `is_completed` flips at `lastPage == pageCount`.
- `test_library_route` — **CRITICAL**: POST `/api/library/{sid}/{mid}` calls `updateManga({id, patch:{inLibrary: true}})` (NOT `updateMangaCategories`); DELETE calls `updateManga({id, patch:{inLibrary: false}})`; SQLite mirror is updated; on Suwayomi failure, local mirror is rolled back.
- `test_settings_route` — get/set NSFW flag; subsequent `/sources` request filters accordingly.
- `test_extensions_install` — `POST /api/extensions/{pkg}/install` sends `updateExtension(id: pkg, patch: {install: true})`; `uninstall` sends `{uninstall: true}`; `sources` cache invalidated. **No `/toggle` endpoint exists.**
- `test_proxy_ssrf` — rejects `http://`/`file://`/`ftp://`; rejects host not in allowlist; resolves `localhost`/`127.0.0.1`/`169.254.169.254`/`10.0.0.0/8` and blocks; does not follow redirects; aborts when `Content-Length` > 50 MB.
- `test_cache` — TTL expiry; key collision when query params reordered.

### 8.2 Frontend verification (browser tool, no unit tests for MVP)

End-to-end smoke after `docker compose up`:

1. Open `http://localhost:3000/sources`. Confirm at least one Suwayomi-installed source renders.
2. Click a source → `/sources/{id}` → switch to "Popular" tab → grid loads.
3. Click a manga → detail page with chapter list → click "Add to Library" → button changes to "Remove from Library" (UI mirror reflects `inLibrary: true` from Suwayomi).
4. Click chapter → reader page → scroll → images appear.
5. Background the tab 30 s → reopen → click "Continue Reading" on home → land on last chapter at last page.
6. `/browse` → search for a Keiyoushi extension not yet installed → click "Install" → toast → eventually source appears in `/sources` (Suwayomi's install is async; 5–30 s).
7. Settings → toggle NSFW on → reload `/sources` → non-SAFE sources appear.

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
- **Nested filter `extension.isInstalled` on `Query.sources`** — for MVP we filter in Python after the unfiltered fetch
- **Custom categories / `updateMangaCategories`** — single "Library" view backed by `MangaType.inLibrary`; no per-category filtering in MVP
- **Per-chapter `isBookmarked`** — not surfaced in the UI even though `UpdateChapterPatchInput` supports it

These are explicitly deferred. The PRD's success metrics in §6 are still satisfied because the *infrastructure* is in place to add them later.

---

## 10. Risks

| Risk | Mitigation |
|---|---|
| Suwayomi schema drift | Pin schema snapshot in `docs/superpowers/specs/suwayomi-schema.graphql`; on server upgrade, re-run introspection and diff. Tests fail loudly if a field disappears. |
| Keiyoushi `index.json` shape change | Pinned real fixture `backend/tests/fixtures/keiyoushi_index_real.json`; tests parse it; mapping function is isolated in `services/catalog.py` and easy to update. |
| SSRF via image proxy | Allowlist + DNS pre-resolution + no-redirects. Covered by `test_proxy_ssrf`. |
| Stale data after extension install/uninstall | 6 h cache TTL on `/sources`; explicit invalidation in `extensions.py` after every install/uninstall. |
| Stale data after library toggle | `manga:{id}` cache invalidated on every POST/DELETE `/library/...`; Suwayomi is the source of truth and is called first. |
| Suwayomi restart loses local install state | Mount Suwayomi's data dir as a Docker volume. |
| User expects a "disable source" toggle | Settings UI does not show one; uninstalling is documented in "Manage extensions" with a confirmation dialog. |
| Library button does nothing on Suwayomi (silent mirror) | Test asserts Suwayomi `updateManga` was called with `inLibrary: true/false` and that the response was inspected for confirmation. |
| Selection drift from schema (e.g. `extension { packageName }` instead of `pkgName`, `chapters(first: ...){nodes...}` instead of plain array) | The pinned schema is the only source of truth. `lsp`/grep verification in `services/suwayomi.py` against `docs/superpowers/specs/suwayomi-schema.graphql` before each major refactor. |
