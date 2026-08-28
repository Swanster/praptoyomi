# Komik

A self-hosted web reader for the Keiyoushi extension ecosystem. Komik is the
same idea as [Suwayomi-WebUI](https://github.com/Suwayomi/Suwayomi-WebUI) —
browse and read manga through Keiyoushi's source catalogue — but with a
custom webtoon reader UX, personal library, and reading-progress tracking
on top of the Suwayomi backend. Keiyoushi's 1.000+ extensions are run by
Suwayomi-Server; Komik is the thin proxy and the UI in front of it.

## Architecture

```
+-------- Browser (localhost:3000) ------------------------------------+
|  Next.js 14 App Router: Browse -> Source -> Manga -> Chapter -> Read|
|  <img src="/api/chapter/{id}/page/{i}">   <-- always app-owned      |
+-----------------------+--------------------------------------------+
                        |  (same-origin, no NEXT_PUBLIC_API_BASE)
                        v
+-----------------------+--------------------------------------------+
|  FastAPI (compose-internal, exposed on :8000)                       |
|  /api/:path*  <- rewritten by next.config.mjs                       |
|  +-------------------+   +-----------+                              |
|  | GraphQL proxy +   |   | State     |                              |
|  | page stream proxy |-->| aiosqlite |                              |
|  | (httpx async)     |   |  + WAL    |                              |
|  +-------------------+   +-----------+                              |
+--------------+-----------------------------------------------------+
               |  GraphQL + REST (compose-internal only)
               v
+-----------------------+--------------------------------------------+
|  Suwayomi-Server (container 'suwayomi', :4567 inside compose)       |
|  Keiyoushi extensions (.apk) loaded at startup                      |
+---------------------------------------------------------------------+
```

**Network boundary (HARD):** the browser only ever talks to
`localhost:3000` (Next.js). Next.js reverse-proxies every request whose
path begins with `/api/` to FastAPI internally, including the page-image
stream (`/api/chapter/{chapterId}/page/{i}`). The browser never sees
Suwayomi's relative paths — they are rewritten to app-owned paths before
the response is cached or returned. See `docs/superpowers/specs/2026-08-28-komik-reader-design.md`
§1 (System Architecture) and §3.8 (Chapter page images).

## Three ID spaces

Keiyoushi / Suwayomi use three different ID types. **Never conflate them.**

| ID           | Type         | Source                                  | Used for                                  |
|--------------|--------------|-----------------------------------------|-------------------------------------------|
| `pkgName`    | `String`     | `ExtensionType.pkgName` / Keiyoushi `extensions[].packageName` | Install / uninstall; the "Install more" picker |
| `SourceType.id` | `LongString` | Suwayomi-assigned                       | Browse / read; every `/api/sources/...` URL |
| `MangaType.id` / `ChapterType.id` | `Int` | Suwayomi-assigned          | Manga detail; library; progress FK; `updateChapter.id` |

A single Keiyoushi APK can expose one `SourceType` per language it
supports, so one `pkgName` maps to many `SourceType.id` values, one per
`lang`. API routes take `SourceType.id` in path params; `pkgName` only
appears in `/api/extensions/{pkgName}/install` and `/uninstall`. See
spec §3.5.

## Prerequisites

- Docker Engine 24+ with the `docker compose` v2 plugin
  (recommended path)
- For host-side dev (no Docker):
  - Python 3.12
  - Node 20
  - Java 17+ (only if you want to run Suwayomi without Docker)
  - `uv` (Python package manager)
  - `npm`

## Quick start — Docker (recommended)

```bash
git clone <repo-url> komik
cd komik
docker compose up -d --build
sleep 30
```

Verify each tier is up:

```bash
# Suwayomi (GraphQL)
curl -s http://localhost:4567/api/graphql \
  -H 'Content-Type: application/json' \
  -d '{"query":"{ aboutServer { name version } }"}'

# FastAPI (direct — should be unreachable from the browser, fine from host)
curl -i http://localhost:8000/api/health

# Next.js rewrite proxying to FastAPI — note the `server: uvicorn` header
curl -i http://localhost:3000/api/health
```

Then open `http://localhost:3000` in a browser.

## Quick start — host-side dev (no Docker)

Run each service in its own terminal. `docker compose` is not required;
all three can run on the host as long as they can reach each other.

### 1. Suwayomi

Either download the JAR directly or use `gh release download`:

```bash
# Option A: from a release tag
gh release download --repo Suwayomi/Suwayomi-Server --pattern '*all.jar'

# Option B: from the published image (any of these works)
docker run --rm -p 4567:4567 ghcr.io/suwayomi/suwayomi-server:latest
```

Confirm:

```bash
curl -s http://localhost:4567/api/graphql \
  -H 'Content-Type: application/json' \
  -d '{"query":"{ aboutServer { name version } }"}'
```

### 2. Backend (FastAPI on :8000)

```bash
cd backend
uv sync
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Environment variables are read from `.env.example`'s keys (see
`docker-compose.yml` for the canonical set): `KOMIK_DB_PATH`,
`SUWAYOMI_URL`, `SUWAYOMI_API_URL`, `SUWAYOMI_PAGE_BASE_URL`,
`CORS_ORIGINS`, `PROXY_ALLOWED_HOSTS`, `LOG_LEVEL`. When running on the
host (not in compose), override the Suwayomi URL to
`http://localhost:4567`.

If `:8000` is already in use, identify the bound PID and kill it. On
this machine a stale `uvicorn` from a previous session is bound to
`:8000` (PID `29743`); run `kill 29743` (or `lsof -i :8000` / `fuser
8000/tcp` to find the current PID).

### 3. Frontend (Next.js on :3000)

```bash
cd frontend
npm install
BACKEND_URL=http://localhost:8000 npm run dev
```

`BACKEND_URL` tells the `next.config.mjs` rewrite where to forward
`/api/:path*` (in Docker compose the destination defaults to the
compose-internal `http://backend:8000`; on the host you must set it
explicitly). The browser still hits `http://localhost:3000` and never
sees `:8000`.

## Running the test suite

```bash
cd backend
uv run pytest -v
```

**53/53 pass.** The suite defends the contract documented in spec §8.1:
catalog sync (against the pinned Keiyoushi fixture), Suwayomi GraphQL
client, in-process cache TTLs, the SSRF-hardened image proxy fallback,
the chapter-page rewrite (`/api/chapter/{id}/pages` returns only
app-owned paths), the page-image streaming endpoint
(`/api/chapter/{id}/page/{i}`), the source / library / progress /
settings / extension services, the pydantic schemas, and all ten HTTP
routes (including the chapter-page rewrite and the streaming proxy).

## End-to-end smoke (spec §8.2)

The seven user flows that prove the MVP works in a real browser (spec
§8.2). Each step requires a running stack.

1. Open `http://localhost:3000/sources`. At least one Suwayomi-installed
   source renders.
2. Click a source → `/sources/{id}` → switch to the "Popular" tab → grid
   loads.
3. Click a manga → detail page with chapter list → "Add to Library" →
   button flips to "Remove from Library" (UI mirror of
   `MangaType.inLibrary` from Suwayomi).
4. Click a chapter → reader page → scroll → **all page images load**.
   The network tab shows every request going to `localhost:3000` /
   FastAPI; no request to `localhost:4567` or any Suwayomi host.
5. Background the tab 30 s → reopen → "Continue Reading" on home lands
   on the last chapter at the last page.
6. `/browse` → search for a Keiyoushi extension not yet installed →
   "Install" → toast → source appears in `/sources` within 5–30 s
   (Suwayomi install is async).
7. Settings → toggle NSFW on → reload `/sources` → non-`SAFE` sources
   appear.

**Static contract is fully verified** (see
`.superpowers/sdd/komik-reader/task-13-report.md`): 10/10 static checks
green, 53/53 backend tests, `tsc --noEmit` clean, no browser-visible
references to `:8000`, `:4567`, or `NEXT_PUBLIC_API_BASE`. The dynamic
browser walk itself is deferred until a Docker-capable environment is
available — Suwayomi cannot be brought up in the verification host (no
`docker` binary, no `/var/run/docker.sock`).

## Project structure

```text
.
├── docker-compose.yml          # suwayomi + backend + frontend
├── .env.example                # all environment variables
├── DESIGN.md                   # original design (kept for history)
├── prd.md                      # original PRD (kept for history)
├── data/                       # SQLite db lives here (gitignored)
├── backend/                    # FastAPI :8000 (GraphQL + page-stream proxy + state)
│   ├── app/                    # services/, routers/, schemas/, db/
│   ├── tests/                  # 53 pytest cases; respx mocks Suwayomi
│   ├── Dockerfile
│   ├── pyproject.toml          # uv-managed
│   └── run.sh
├── frontend/                   # Next.js 14 :3000 (App Router)
│   ├── src/app/                # /sources /browse /library /read /settings
│   ├── src/components/         # reader, manga, sources, layout, providers
│   ├── src/lib/api.ts          # all calls are relative /api/...
│   ├── next.config.mjs         # /api/:path* rewrite
│   ├── Dockerfile
│   └── package.json
├── docs/superpowers/
│   ├── specs/                  # 2026-08-28-komik-reader-design.md, suwayomi-schema.graphql
│   └── plans/                  # 2026-08-28-komik-reader.md (13 tasks)
└── .superpowers/sdd/komik-reader/   # progress.md + task-{1..13}-report.md
```

## Key design decisions

- **Suwayomi runs the Keiyoushi extensions; we never run them ourselves.**
  Keiyoushi extensions are Android `.apk` files that depend on the
  Tachiyomi Android runtime; they cannot run on a JVM. Tachidesk has
  been rebranded to Suwayomi-Server and is the canonical runtime. All
  source fetching, chapter listing, and page scraping is delegated to
  Suwayomi. See spec §0.
- **All extension state lives in Suwayomi; FastAPI is a thin proxy +
  page-image streamer + personal state mirror.** The browser-visible API
  is small: `GET /api/sources`, `GET /api/sources/{id}/{popular|latest|search}`,
  `GET /api/manga/{id}`, `GET /api/chapter/{id}/pages` (with app-owned
  page paths), `GET /api/chapter/{id}/page/{i}` (streamed), plus library
  / progress / settings / catalog / extensions / proxy endpoints. See
  spec §1, §3.10.
- **`pages[i]` is rewritten to `/api/chapter/{id}/page/{i}` before the
  response is cached or returned.** The streaming endpoint re-fetches
  the Suwayomi upstream bytes server-side; the Suwayomi hostname is
  never exposed to the browser. This is the single contract that makes
  the network boundary hold. See spec §3.8.
- **Library add/remove is `updateManga({patch:{inLibrary: true|false}})`.**
  `updateMangaCategories` is reserved for category assignment and is
  **not** used for add/remove. See spec §3.2.
- **Install/uninstall is `updateExtension({id: pkgName, patch: {install |
  uninstall: true}})`.** There is no enable/disable toggle — Suwayomi
  does not support one. Uninstall is the only way to remove a source.
  See spec §3.2 and §9.
- **Three ID spaces — see the table above.** `pkgName` (String) for
  install operations, `SourceType.id` (LongString) for browse/read,
  `MangaType.id` / `ChapterType.id` (Int) for detail/pages. See spec
  §3.5.

## Troubleshooting

- `docker compose` fails with "command not found" → install Docker
  Engine 24+ and the `docker compose` v2 plugin. The host shell may
  have `docker` but not the v2 plugin; check `docker compose version`.
- `:8000 already in use` → find the bound PID
  (`lsof -i :8000` or `fuser 8000/tcp`) and kill it. On the current
  host, `kill 29743` clears a stale `uvicorn` from a previous session.
- Next.js shows `502 Bad Gateway` from the rewrite →
  `docker compose logs backend`; usually `SUWAYOMI_API_URL` is wrong or
  Suwayomi isn't up yet. Allow ~30 s for Suwayomi's JVM to warm up.
- Page images don't load → confirm Suwayomi is reachable from the
  backend container:
  ```bash
  docker compose exec backend \
    curl http://suwayomi:4567/api/graphql \
      -H 'Content-Type: application/json' \
      -d '{"query":"{ aboutServer { name } }"}'
  ```
  If that fails, the compose network DNS is broken or Suwayomi is
  still booting. If it succeeds, the streaming endpoint should serve
  bytes (`Cache-Control: public, max-age=86400, immutable`).
- NSFW filter doesn't work → check `GET /api/settings` and confirm
  `nsfw_enabled` is set. Remember `SourceType.contentWarning` is one of
  `ContentWarning = {SAFE, MIXED, NSFW}` — there is **no** `NONE`. A
  source is "NSFW" when `contentWarning != SAFE`. Keiyoushi's
  `index.json` uses the prefix `CONTENT_WARNING_*`; the mapping lives
  in `backend/app/services/catalog.py`.

## Spec and plan references

- `docs/superpowers/specs/2026-08-28-komik-reader-design.md` —
  authoritative spec (approved 2026-08-28; replaces `DESIGN.md`).
- `docs/superpowers/plans/2026-08-28-komik-reader.md` — implementation
  plan, 13 tasks.
- `docs/superpowers/specs/suwayomi-schema.graphql` — pinned Suwayomi
  GraphQL schema snapshot.
- `.superpowers/sdd/komik-reader/progress.md` — task ledger.
- `.superpowers/sdd/komik-reader/task-13-report.md` — smoke
  verification report (static contract fully verified; dynamic walk
  deferred to a Docker-capable env).

## Out of scope (MVP)

Per spec §9:

- Multi-user / authentication
- Public deployment / HTTPS / domain
- Paged (single/double page) reader — webtoon only
- Offline reading / downloads
- Tracker integrations (AniList, MAL)
- Backup / restore (Suwayomi has its own)
- Mobile native apps
- Per-source enable/disable (Suwayomi has no toggle; uninstall is the
  only way to remove a source)
- Nested `extension.isInstalled` filter on `Query.sources` — for MVP
  we fetch all `SourceType` rows and filter Python-side
- Custom categories / `updateMangaCategories`
- Per-chapter `isBookmarked` (the field is supported by
  `UpdateChapterPatchInput` but not surfaced in the UI)
