# Design: Komik Reader Web Application

> **Status:** Approved 2026-08-28. Replaces DESIGN.md (kept for history).
> **Scope:** MVP end-to-end: browse source → see manga → see chapters → read (webtoon).
> **Authoritative references (verified at design time):**
> - Suwayomi GraphQL schema: `docs/superpowers/specs/suwayomi-schema.graphql` (snapshot of `Suwayomi-VUI/main/schema.graphql`).
> - Suwayomi page-URL construction: read directly from `Suwayomi-Server/.../graphql/mutations/ChapterMutation.kt::fetchChapterPages` (line 460) — the `pages[i]` field is a relative path on the Suwayomi server, not an absolute CDN URL.
> - Keiyoushi catalog sample: `backend/tests/fixtures/keiyoushi_index_real.json` (pinned snapshot of `keiyoushi/extensions/repo/index.json` at 2026-08-28, 1.39 MB, 1.377 extensions).

---

## 0. Reality Check

The original `DESIGN.md` assumed we could scrape Keiyoushi sources by writing per-site Python scrapers. That assumption is wrong:

- Keiyoushi extensions are Android `.apk` files (Kotlin) that depend on `eu.kanade.tachiyomi.*` Android runtime. They **cannot** run on a standard JVM.
- Tachidesk has been **rebranded to Suwayomi-Server** (Java 17+). It is the canonical runtime for these extensions and exposes a GraphQL API.
- Goal "1.000+ sources" (PRD §6) is reachable **only by delegating to Suwayomi**, not by hand-writing scrapers.

**This design therefore treats Suwayomi-Server as a non-negotiable dependency** and limits our code to: thin GraphQL proxy + page-image streaming proxy + personal state + custom UI.

---

## 1. System Architecture

```
+------------------------------------------------------------------+
|                     Browser (localhost:3000)                      |
|  Next.js 14 App Router: Browse → Source → Manga → Chapter → Read  |
|  <img src="/api/chapter/{id}/page/{i}">    <-- always app-owned  |
+--------+----------------------------------------------+----------+
         |                                              |
         | REST/JSON                                    | <img>
         v                                              v
+--------+-------------------------------+   +---------+-----------+
|       FastAPI Backend (port 8000)      |   | Suwayomi-Server     |
|                                        |   | (port 4567, Docker) |
|  +-------------------+   +-----------+ |   |                     |
|  | GraphQL proxy +   |   | State     | |   | Keiyoushi           |
|  | page stream proxy ├──>│ aiosqlite │ |   | extensions (.apk)   |
|  | (httpx async)     │   │  + WAL    | |   | loaded at startup   |
|  +---------+---------+   +-----------+ |   +----------+----------+
|            |                           |              ^
|  +---------v--------+                  |              |
|  | cache (TTLCache) |                  |  GraphQL     |
|  | 6h / 1h / 30min  |                  |  + REST      |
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

**Network boundary (HARD):** the browser only ever talks to `localhost:3000` (Next.js). Next.js talks to FastAPI `8000`. FastAPI talks to Suwayomi `4567` over the Docker internal network. The browser **never** talks to Suwayomi directly and **never** talks to FastAPI on `:8000` directly either — Next.js reverse-proxies every request whose path begins with `/api/` to FastAPI internally. This applies to JSON endpoints **and** image streams. There is no `NEXT_PUBLIC_API_BASE`; the client uses same-origin relative URLs.

---

## 2. Data Model (SQLite, WAL)

Cached/derived state only. Authoritative data lives in Suwayomi.

```sql
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS keiyoushi_extensions (
    package_name TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    content_warning TEXT NOT NULL,
    apk_url TEXT,
    jar_url TEXT,
    icon_url TEXT,
    version_name TEXT,
    version_code TEXT,
    raw_json TEXT,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS keiyoushi_sources (
    id TEXT NOT NULL,
    package_name TEXT NOT NULL,
    name TEXT NOT NULL,
    language TEXT NOT NULL,
    home_url TEXT,
    PRIMARY KEY (package_name, id),
    FOREIGN KEY (package_name) REFERENCES keiyoushi_extensions(package_name) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    package_name TEXT NOT NULL,
    display_name TEXT NOT NULL,
    name TEXT NOT NULL,
    lang TEXT NOT NULL,
    icon_url TEXT,
    home_url TEXT,
    is_nsfw INTEGER NOT NULL DEFAULT 0,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0,
    order_idx INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS library_manga (
    source_id TEXT NOT NULL,
    manga_id INTEGER NOT NULL,
    added_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source_id, manga_id)
);

CREATE TABLE IF NOT EXISTS reading_progress (
    source_id TEXT NOT NULL,
    manga_id INTEGER NOT NULL,
    chapter_id INTEGER NOT NULL,
    last_page INTEGER NOT NULL DEFAULT 0,
    page_count INTEGER NOT NULL DEFAULT 0,
    is_completed INTEGER NOT NULL DEFAULT 0,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source_id, manga_id)
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_ke_sources_pkg ON keiyoushi_sources(package_name);
CREATE INDEX IF NOT EXISTS idx_ke_sources_lang ON keiyoushi_sources(language);
CREATE INDEX IF NOT EXISTS idx_sources_lang_nsfw ON sources(lang, is_nsfw);
CREATE INDEX IF NOT EXISTS idx_library_added ON library_manga(added_at DESC);
CREATE INDEX IF NOT EXISTS idx_progress_updated ON reading_progress(updated_at DESC);
```

**Why this shape:**
- All Suwayomi IDs are stored **as Suwayomi gives them** (no remapping). `source_id` is a `LongString`; `manga_id`/`chapter_id` are `Int`.
- We do not duplicate manga metadata (title, author, description). Fetched on demand via `Query.manga(id)`.
- Single-user: no `user_id` columns.
- Keiyoushi catalog rows are **separate** from installed `sources`. They exist only to populate the "Install more" picker.
- `library_manga` is a simple `(source_id, manga_id)` mirror of `MangaType.inLibrary`.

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
| Chapter pages | `Mutation.fetchChapterPages(input: {chapterId: Int!, format?: String})` | `pages: [String!]`, `chapter { id, mangaId, sourceId, pageCount }`. **Each `pages[i]` is a RELATIVE path on the Suwayomi server** (see §3.8), not a CDN URL. The relative path is opaque to the browser and must be wrapped before reaching it. |
| Push progress | `Mutation.updateChapter(input: {id: Int!, patch: UpdateChapterPatchInput!})` | patch: `{lastPageRead?: Int, isRead?: Boolean, isBookmarked?: Boolean}` (all optional) |
| **Add/remove manga from library** | `Mutation.updateManga(input: {id: Int!, patch: {inLibrary: Boolean}})` | `manga: MangaType!`. **`UpdateMangaPatchInput.inLibrary` is nullable** (`Boolean`, not `Boolean!`). **`updateMangaCategories` is NOT used for add/remove** — it only assigns an existing library manga to a category. |
| Move manga between categories (deferred) | `Mutation.updateMangaCategories(input: {...})` | out of scope for MVP |
| List extensions (any) | `Query.extensions(condition, filter, order, first: Int, last: Int, offset: Int): ExtensionNodeList!` | `nodes { pkgName, name, lang, versionName, isInstalled, hasUpdate, contentWarning, iconUrl, source { nodes { id, lang, name, displayName, isNsfw } } }`. We pass `filter: {isInstalled: {equalTo: true}}` and `first: 500`. |
| Install / uninstall extension | `Mutation.updateExtension(input: {id: String!, patch: UpdateExtensionPatchInput!})` | `id` is the `ExtensionType.pkgName`; patch is exactly one of `{install: true}` or `{uninstall: true}` or `{update: true}`. **No enable/disable.** |
| Add a Suwayomi extension store | `Mutation.addExtensionStore(input: {indexUrl})` (optional, one-time setup) | |

### 3.3 Filtering installed sources

`SourceType` has no `isInstalled` field. For MVP we fetch all `Query.sources` then filter in Python by `node.extension.isInstalled == true`. Suwayomi currently returns ~1.4 k `SourceType` rows; fine for localhost. Revisit if Suwayomi adds a nested `sources(filter: {extension: {isInstalled: {equalTo: true}}})` input.

### 3.4 NSFW

`SourceType.contentWarning: ContentWarning!` — one of `SAFE`, `MIXED`, `NSFW`. A source is treated as "NSFW" when `contentWarning != SAFE`. A user toggle hides everything not `SAFE`. Keiyoushi's index uses uppercase enum-prefixed strings like `CONTENT_WARNING_NSFW`; these are different from Suwayomi's enum and are mapped centrally in `services/catalog.py`.

### 3.5 Three ID spaces (do not conflate)

| ID | Type | Where from | Used for |
|---|---|---|---|
| `pkg_name` | `String` | Keiyoushi `extensions[].packageName` / Suwayomi `ExtensionType.pkgName` | "Install more" picker; `updateExtension.id` |
| `source_id` | `LongString` | `SourceType.id` (assigned by Suwayomi) | All browse/read URLs in our API |
| `manga_id` | `Int` | `MangaType.id` | Manga detail URL; library; progress FK |
| `chapter_id` | `Int` | `ChapterType.id` | Chapter pages URL; progress FK; `updateChapter.id` |

- A single Keiyoushi extension APK exposes **one `SourceType` per language it supports**. The same `pkg_name` can therefore map to many `source_id` values, one per `lang`.
- Our `sources` table mirrors this: many rows with the same `pkg_name`, each with its own `source_id`.
- Our API routes take `source_id` (LongString) in path params, **never** `pkg_name`. The "Install" button is the only place `pkg_name` is used; that POSTs to `/api/extensions/{pkg_name}/install`.

### 3.6 Keiyoushi `index.json` shape (verified)

The real `https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.json` has this top-level shape (pinned in `backend/tests/fixtures/keiyoushi_index_real.json`):

```json
{
  "name": "Keiyoushi Extensions",
  "extensionList": {
    "extensions": [
      {
        "name": "AHottie",
        "packageName": "eu.kanade.tachiyomi.extension.all.ahottie",
        "versionName": "1.6.4",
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

Key details: `extensionList.extensions[]` (not `extensions[]`); `packageName` (not `pkg`); `sources[].language` (not `lang`); `sources[].homeUrl` present; `contentWarning` uses `CONTENT_WARNING_*` prefix (not Suwayomi's `SAFE`/`MIXED`/`NSFW`).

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
| `GET /api/chapter/{id}/pages` | 30 min | CDN URLs may rotate; URLs in this response are app-owned (see §3.8) |
| `GET /api/catalog/browse` | 24 h | Keiyoushi catalog rotates daily |
| Page image stream (`/api/chapter/{id}/page/{i}`) | 24 h via `Cache-Control` | Image content does not change |
| `GET /api/proxy/image` | 24 h | Fallback for non-Suwayomi URLs |

**No Redis for MVP.** Single-user + localhost; in-process cache suffices.

### 3.8 Chapter page images — app-owned `/api/chapter/{id}/page/{i}` streaming proxy

`fetchChapterPages.pages: [String!]!` is **not** a list of absolute image URLs. Each string is a path on the Suwayomi server, of the form

```
/api/v1/manga/{mangaId}/chapter/{chapterIndex}/page/{pageIndex}?{query}
```

(verified by reading `Suwayomi-Server/.../graphql/mutations/ChapterMutation.kt::fetchChapterPages`, line 460: `"/api/v1/manga/${chapter.mangaId}/chapter/${chapter.index}/page/${index}$params"`).

Spec §1 forbids the browser from talking to Suwayomi directly. We **never** return these paths to the browser. Instead the FastAPI router rewrites each `pages[i]` to an **app-owned** URL that the browser can fetch:

- `pages[i]` (Suwayomi relative path) → `/api/chapter/{chapterId}/page/{i}` (app-owned relative URL).

When the browser hits `/api/chapter/{chapterId}/page/{i}`, the FastAPI `chapter` router:

1. Validates `i` against the chapter's `pageCount` (the value returned by `fetchChapterPages` and stored in cache).
2. Re-fetches `fetchChapterPages` if no `pages[i]` is cached, then maps index `i` to the Suwayomi path stored at that index.
3. Streams the response body from `http://suwayomi:4567{suwayomi_path}` (Docker-internal hostname, NOT browser-reachable). Sets `Content-Type` from upstream. Sets `Cache-Control: public, max-age=86400, immutable`. No redirects. 50 MB cap (consistent with §3.9).

**Network boundary preserved:** the browser's `<img src="/api/chapter/{id}/page/{i}">` only ever reaches `localhost:3000` (which is reverse-proxied to FastAPI). The Suwayomi hostname is never exposed to the browser. `http://suwayomi:4567` works for FastAPI's container-to-container call because Docker DNS resolves it; that hostname is not browser-resolvable, which is the whole point.

**Implementation note (not a contract change):** if we later want to reduce the per-image round-trip, we can add an `httpx.AsyncClient` connection pool tuned for image streaming; for MVP, default pool is fine.

### 3.9 SSRF-hardened image proxy (fallback)

The proxy endpoint `/api/proxy/image?url=&referer=` exists for non-Suwayomi URLs (e.g. an extension that returns an absolute CDN thumbnail, or the Keiyoushi icon). It is the fallback path; the reader does not use it directly.

- **Scheme allowlist:** `https` only. Reject `http`, `ftp`, `data`, `file`, `gopher`, etc.
- **Host allowlist:** only hosts in `settings.proxy_allowed_hosts` (config) plus hosts we have actually seen returned by Suwayomi.
- **DNS pre-resolution:** resolve the hostname to a list of IPs **before** the request. Reject if any IP is in `127.0.0.0/8`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.0.0/16`, `::1/128`, `fc00::/7`, or `0.0.0.0`. This blocks DNS-rebinding and intranet probing.
- **No redirects:** disable `httpx` redirect following. If a 3xx arrives, return the upstream's status to the client without following.
- **Size cap:** abort if `Content-Length` > 50 MB, or if the chunked stream exceeds 50 MB.
- **Headers:** forward `User-Agent` (random desktop pool) and `Referer` (from query param, host also allowlisted) only. Strip cookies, auth headers, and `X-Forwarded-*`.
- **Response cache:** `Cache-Control: public, max-age=86400, immutable`.

### 3.10 Catalog sync (Keiyoushi)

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
| GET | `/chapter/{chapter_id}/pages` | `fetchChapterPages` (return with **rewritten** `pages: [String!]`) | 30 min |
| GET | `/chapter/{chapter_id}/page/{page_index}` | streams from `http://suwayomi:4567{page_path}` | 24 h via `Cache-Control` |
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

**No `/extensions/{pkg}/toggle` endpoint.** No toggle in Suwayomi.

**Library add/remove is `updateManga({patch:{inLibrary: …}})`, never `updateMangaCategories`.** `updateMangaCategories` is reserved for category assignment.

**`/api/chapter/{chapter_id}/pages` response shape (per §3.8):**

```json
{
  "chapter_id": 9,
  "manga_id": 1,
  "source_id": "a:en",
  "page_count": 24,
  "pages": ["/api/chapter/9/page/0", "/api/chapter/9/page/1", ...]
}
```

Every entry in `pages` is an **app-owned** path under our `/api` prefix, not a Suwayomi path.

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
│   └── page.tsx            # Webtoon reader; images from /api/chapter/{id}/page/{i}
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
- `<img src="/api/chapter/9/page/3">` — **same-origin relative URL**, no host. Next.js' `/api/:path*` rewrite forwards the request to FastAPI (port 8000) inside the Docker network, which then streams from Suwayomi. The browser never opens a direct connection to FastAPI on `:8000` or to Suwayomi.
- Floating page counter at bottom-right, visible 1 s after scroll stops.
- Four-quadrant tap zones: left/right halves → scroll 1 viewport; top/bottom quarters → toggle header/footer.
- Keyboard: `Space` / `PageDown` = next viewport, `Esc` = exit reader.
- Save progress: POST `/api/progress` debounced 5 s, plus on `visibilitychange` and on unmount.

### 5.3.1 Frontend client — same-origin `/api/...`

There is **no** `NEXT_PUBLIC_API_BASE`. The typed `lib/api.ts` wraps each call in a leading `/api/...` (relative). This guarantees same-origin semantics; CORS is never an issue because the browser only ever sees `localhost:3000`. The Next.js dev server (and production build) reverse-proxies `/api/:path*` to FastAPI:

```js
// next.config.mjs
const nextConfig = {
  async rewrites() {
    return [{ source: '/api/:path*', destination: 'http://backend:8000/api/:path*' }];
  },
};
export default nextConfig;
```

In Docker compose, both services are on the same compose network so `http://backend:8000` resolves to the FastAPI container. The browser is unaffected. For non-Docker local dev, set the destination to `http://localhost:8000` — the browser URL is still just `localhost:3000`. No runtime env var is required for the client.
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
│   ├── pyproject.toml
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
│   │   │   ├── catalog.py
│   │   │   ├── cache.py
│   │   │   ├── proxy.py                       # SSRF-hardened fallback
│   │   │   ├── pages.py                       # NEW: page-index → Suwayomi path, streaming
│   │   │   ├── progress.py
│   │   │   ├── library.py                     # updateManga + mirror
│   │   │   ├── extensions.py
│   │   │   ├── settings.py
│   │   │   └── sources.py
│   │   └── routers/
│   │       ├── health.py
│   │       ├── sources.py
│   │       ├── manga.py
│   │       ├── chapter.py                     # GET /pages (rewritten) + GET /page/{i}
│   │       ├── library.py
│   │       ├── progress.py
│   │       ├── settings.py
│   │       ├── extensions.py
│   │       ├── catalog.py
│   │       └── proxy.py
│   └── tests/
│       ├── conftest.py
│       ├── fixtures/keiyoushi_index_real.json
│       ├── test_catalog_sync.py
│       ├── test_suwayomi_client.py
│       ├── test_sources_routes.py
│       ├── test_manga_routes.py
│       ├── test_chapter_pages_route.py        # verifies rewrite
│       ├── test_chapter_page_stream.py        # NEW: integration test for /page/{i}
│       ├── test_progress_route.py
│       ├── test_library_route.py
│       ├── test_settings_route.py
│       ├── test_extensions_install.py
│       ├── test_proxy_ssrf.py
│       └── test_cache.py
└── frontend/
    ├── package.json
    ├── next.config.mjs          # /api/:path* → http://backend:8000/api/:path*
    ├── tailwind.config.ts
    ├── tsconfig.json
    ├── Dockerfile
    ├── src/
    │   ├── app/
    │   ├── components/
    │   │   ├── ui/
    │   │   ├── layout/                        # Sidebar, Topbar, ThemeToggle
    │   │   ├── reader/                        # WebtoonViewer, ImageItem, PageCounter
    │   │   ├── manga/                         # MangaCard, ChapterList, MangaHeader
    │   │   ├── sources/                       # SourceCard, SourceGrid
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

**Backend** (`pyproject.toml`): `fastapi`, `uvicorn[standard]`, `aiosqlite`, `httpx`, `pydantic`, `pydantic-settings`, `cachetools`, `pytest`, `pytest-asyncio`, `respx`.

**Frontend** (`package.json`): `next@14`, `react@18`, `typescript@5`, `tailwindcss@3`, `@tanstack/react-query@5`, `zustand`, `lucide-react`, `clsx`, `tailwind-merge`.

**Infra** (`docker-compose.yml`): `ghcr.io/suwayomi/suwayomi-server:latest` (JRE 17+). Port 4567. Volume mount for extension cache so installs persist. Backend: Python 3.12-slim. Frontend: Node 20-alpine + dev server.

---

## 8. Verification

### 8.1 Backend tests (pytest + httpx + respx)

- `test_catalog_sync` — uses pinned `keiyoushi_index_real.json`; assert 1.377+ extensions after sync; verify `packageName`, `resources.apkUrl`, `sources[].language`, `sources[].homeUrl`; verify `CONTENT_WARNING_NSFW` mapped to local NSFW flag.
- `test_suwayomi_client` — verifies exact GraphQL operations from §3.2 with the right field selections; includes `set_in_library` calling `updateManga({patch:{inLibrary: ...}})`.
- `test_sources_routes` — `/api/sources` returns Suwayomi response verbatim; cache hit on second call; NSFW filter (contentWarning != SAFE) honored.
- `test_manga_routes` — uses `fetchMangaAndChapters` (not deprecated `fetchManga`/`fetchChapters`).
- `test_chapter_pages_route` — returns `pages: [String!]`; **every entry starts with `/api/chapter/...`** (NOT `/api/v1/...`); the Suwayomi relative path `/api/v1/...` must never appear in the response.
- `test_chapter_page_stream` (integration) — using `httpx.MockTransport` for the Suwayomi side: GET `/api/chapter/9/page/0` issues an internal request to `http://suwayomi:4567/api/v1/manga/1/chapter/2/page/0?...`; response body bytes are streamed through unchanged; `Content-Type` is propagated; `Cache-Control: public, max-age=86400, immutable` is set; non-existent index returns 404.
- `test_progress_route` — POST writes to SQLite AND pushes to Suwayomi `updateChapter`; `is_completed` flips at `lastPage == pageCount`.
- `test_library_route` — POST/DELETE updates both local SQLite and Suwayomi `updateManga` with `inLibrary` patch.
- `test_settings_route` — get/set NSFW flag; subsequent `/sources` request filters accordingly.
- `test_extensions_install` — `POST /api/extensions/{pkg}/install` sends `updateExtension(id: pkg, patch: {install: true})`; `uninstall` sends `{uninstall: true}`; `sources` cache invalidated. **No `/toggle` endpoint exists.**
- `test_proxy_ssrf` — rejects `http://`/`file://`/`ftp://`; rejects host not in allowlist; resolves `localhost`/`127.0.0.1`/`169.254.169.254`/`10.0.0.0/8` and blocks; does not follow redirects; aborts when `Content-Length` > 50 MB.
- `test_cache` — TTL expiry; key collision when query params reordered.

### 8.2 Frontend verification (browser tool, no unit tests for MVP)

End-to-end smoke after `docker compose up`:

1. Open `http://localhost:3000/sources`. Confirm at least one Suwayomi-installed source renders.
2. Click a source → `/sources/{id}` → switch to "Popular" tab → grid loads.
3. Click a manga → detail page with chapter list → click "Add to Library" → button changes to "Remove from Library" (UI mirror reflects `inLibrary: true` from Suwayomi).
4. Click chapter → reader page → scroll → **all page images load** (this is the test that catches the page-URL bug if §3.8 is wrong). Network tab shows every request going to `localhost:3000`/FastAPI; **no request goes to `localhost:4567` or any Suwayomi host from the browser**.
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
- **Custom categories / `updateMangaCategories`** — single "Library" view backed by `MangaType.inLibrary`
- **Per-chapter `isBookmarked`** — not surfaced in the UI even though `UpdateChapterPatchInput` supports it

These are explicitly deferred. The PRD's success metrics in §6 are still satisfied because the *infrastructure* is in place to add them later.

---

## 10. Risks

| Risk | Mitigation |
|---|---|
| Suwayomi schema drift | Pin schema snapshot in `docs/superpowers/specs/suwayomi-schema.graphql`; on server upgrade, re-run introspection and diff. Tests fail loudly if a field disappears. |
| Keiyoushi `index.json` shape change | Pinned real fixture `backend/tests/fixtures/keiyoushi_index_real.json`; tests parse it; mapping function is isolated in `services/catalog.py`. |
| SSRF via fallback image proxy | Allowlist + DNS pre-resolution + no-redirects. Covered by `test_proxy_ssrf`. |
| Reader images not loading because of a page-URL contract mistake | `test_chapter_pages_route` asserts the response contains only `/api/chapter/...` paths, never `/api/v1/...`. `test_chapter_page_stream` exercises the full stream path end-to-end. |
| Stale data after extension install/uninstall | 6 h cache TTL on `/sources`; explicit invalidation in `extensions.py` after every install/uninstall. |
| Stale data after library toggle | `manga:{id}` cache invalidated on every POST/DELETE `/library/...`; Suwayomi is the source of truth and is called first. |
| Suwayomi restart loses local install state | Mount Suwayomi's data dir as a Docker volume. |
| User expects a "disable source" toggle | Settings UI does not show one; uninstalling is documented in "Manage extensions" with a confirmation dialog. |
| Mixed/NSFW confusion across Suwayomi vs Keiyoushi enums | `ContentWarning` mapping is isolated in `services/catalog.py`. |
| Library button does nothing on Suwayomi (silent mirror) | Test asserts Suwayomi `updateManga` was called with `inLibrary: true/false` and that the response was inspected for confirmation. |
| Selection drift from schema (e.g. `extension { packageName }` instead of `pkgName`, `chapters(first: ...){nodes...}` instead of plain array) | The pinned schema is the only source of truth. CI grep verification in `services/suwayomi.py` against `docs/superpowers/specs/suwayomi-schema.graphql` before each major refactor. |
| Browser hits Suwayomi directly (violates §1 network boundary) | `pages` are always app-owned `/api/chapter/...` paths. The Suwayomi hostname is never returned to the browser. The streaming proxy is the only path that talks to Suwayomi. |
