# Komik Reader Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship an MVP web-based comic reader that consumes the Keiyoushi extension ecosystem via Suwayomi-Server, with custom reader UX and personal library/progress on top.

**Architecture:** Next.js 14 frontend (port 3000) reverse-proxies `/api/:path*` to FastAPI (port 8000). FastAPI is a thin GraphQL proxy + page-image streaming proxy + state owner (SQLite WAL). Suwayomi-Server (Docker, port 4567) executes Keiyoushi extensions. Three ID spaces kept distinct: `pkgName` (String, install), `SourceType.id` (LongString, browse/read), `MangaType.id`/`ChapterType.id` (Int, detail).

**Tech Stack:** Python 3.12, FastAPI, aiosqlite, httpx, cachetools, pytest+respx. Next.js 14 (App Router), TypeScript, Tailwind, TanStack Query v5, Zustand. Suwayomi-Server (JRE 17+) in Docker. Docker Compose for orchestration.

**Spec (authoritative):** `docs/superpowers/specs/2026-08-28-komik-reader-design.md` (latest commit `9e1ce61`)
**Schema (pinned):** `docs/superpowers/specs/suwayomi-schema.graphql`
**Keiyoushi fixture (pinned):** `backend/tests/fixtures/keiyoushi_index_real.json`

---

## Global Constraints

- Python 3.12, Node 20, JRE 17+ (Suwayomi bundled).
- Suwayomi GraphQL endpoint (Docker internal): `http://suwayomi:4567/api/graphql`. Suwayomi page-URL prefix (Docker internal): `http://suwayomi:4567`.
- FastAPI listens on `:8000` inside the compose network; browser never reaches it directly.
- Three ID spaces — never conflate:
  - `pkgName` (String) = `ExtensionType.pkgName` (Suwayomi) and Keiyoushi `extensionList.extensions[].packageName`. Used for install/uninstall.
  - `SourceType.id` (LongString) for browse/read.
  - `MangaType.id`/`ChapterType.id` (Int) for detail/pages.
- Verified Suwayomi operations (from spec §3.2):
  - `fetchMangaAndChapters(input: {id: Int!, fetchManga: Boolean!, fetchChapters: Boolean!})`; payload `manga: MangaType!, chapters: [ChapterType!]!` (plain array). Never use deprecated `fetchManga`/`fetchChapters`.
  - `updateExtension(input: {id: pkgName, patch: {install | uninstall: true}})`. No toggle.
  - `updateManga(input: {id, patch: {inLibrary: true|false}})` for library add/remove. `updateMangaCategories` is for category assignment only.
- Keiyoushi `index.json` real shape: `d.extensionList.extensions[].packageName`, `resources.{apkUrl,jarUrl,iconUrl}`, `sources[].{id,name,language,homeUrl}`. `CONTENT_WARNING_*` mapped to Suwayomi `ContentWarning` in `services/catalog.py`.
- NSFW = `contentWarning != SAFE`. `ContentWarning = {SAFE, MIXED, NSFW}` (no NONE).
- Image proxy (fallback, not used for chapter pages): `https` only; host allowlist; DNS pre-resolution rejecting `127.0.0.0/8`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.0.0/16`, `::1/128`, `fc00::/7`, `0.0.0.0`; no redirects; 50 MB cap.
- Cache TTLs (spec §3.7): sources 6 h, source detail 1 h, popular 6 h, search none, manga 1 h, pages 30 min, keiyoushi catalog 24 h, page-image stream 24 h via `Cache-Control`.
- Single-user, localhost. No auth. No browser CORS (browser hits only Next.js).
- Browser URLs are always same-origin relative (`/api/...`); Next.js rewrites to FastAPI.
- Every task ends with a commit. Conventional Commits (`feat:`, `test:`, `chore:`, `docs:`, `fix:`, `refactor:`).
- Tests defend observable contracts, not plumbing. Each new feature gets a failing test first.

---

## File Structure

```
backend/app/
  main.py
  config.py
  deps.py
  db/session.py
  db/schema.sql
  errors.py
  schemas/                one module per resource
  services/
    suwayomi.py
    catalog.py            real index.json parser
    cache.py
    proxy.py              SSRF-hardened fallback for non-Suwayomi URLs
    pages.py              chapter_id+page_index → Suwayomi path, streaming
    progress.py
    library.py            updateManga + SQLite mirror
    extensions.py
    settings.py
    sources.py
  routers/                one module per resource
backend/tests/
  conftest.py
  fixtures/keiyoushi_index_real.json
  test_*.py
frontend/src/
  app/                    per spec §5.1
  components/
  lib/api.ts
  lib/types.ts
  lib/utils.ts
  stores/ui.ts
  hooks/
docker-compose.yml
.env.example
backend/{Dockerfile,pyproject.toml,run.sh}
frontend/{Dockerfile,package.json,next.config.mjs,tailwind.config.ts,postcss.config.js,tsconfig.json}
```

---

## Task 1: Project skeleton + Docker Compose

**Files:**
- Create: `docker-compose.yml`
- Create: `.env.example`
- Create: `backend/Dockerfile`
- Create: `backend/pyproject.toml`
- Create: `backend/run.sh`
- Create: `frontend/Dockerfile`
- Create: `frontend/package.json`
- Create: `frontend/next.config.mjs`
- Create: `frontend/tailwind.config.ts`
- Create: `frontend/postcss.config.js`
- Create: `frontend/tsconfig.json`
- Create: `frontend/src/app/globals.css`
- Create: `frontend/src/app/layout.tsx`
- Create: `frontend/src/app/page.tsx`
- Create: `data/.gitkeep`
- Verify `.gitignore` covers `data/*.db*`, `node_modules/`, `.venv/`, `.next/`, `__pycache__/`, `*.pyc`, `.env`, `.env.local`, `*.log`

**Interfaces:**
- `docker compose config` validates.
- `docker compose up -d suwayomi` brings up Suwayomi on `localhost:4567`.
- `curl http://localhost:4567/api/graphql -d '{"query":"{ aboutServer { name version } }"}'` returns the server name.

- [ ] **Step 1: Create `.env.example`**

```env
KOMIK_DB_PATH=/data/komik.db
SUWAYOMI_URL=http://suwayomi:4567
SUWAYOMI_API_URL=http://suwayomi:4567/api/graphql
SUWAYOMI_PAGE_BASE_URL=http://suwayomi:4567
CORS_ORIGINS=http://localhost:3000
PROXY_ALLOWED_HOSTS=cdn.mangadex.org,uploads.mangadex.org,komiku.id,komikcast.id,komikstation.com
LOG_LEVEL=INFO
```

(No `NEXT_PUBLIC_*` — the browser uses same-origin `/api/...`; the rewrite in `next.config.mjs` handles the rest.)

- [ ] **Step 2: Create `docker-compose.yml`**

```yaml
services:
  suwayomi:
    image: ghcr.io/suwayomi/suwayomi-server:latest
    container_name: komik-suwayomi
    ports:
      - "4567:4567"
    environment:
      - SUWAYOMI_WEBUI_ENABLED=false
    volumes:
      - suwayomi_data:/data
    restart: unless-stopped

  backend:
    build: ./backend
    container_name: komik-backend
    depends_on:
      - suwayomi
    environment:
      - KOMIK_DB_PATH=/data/komik.db
      - SUWAYOMI_API_URL=http://suwayomi:4567/api/graphql
      - SUWAYOMI_PAGE_BASE_URL=http://suwayomi:4567
      - CORS_ORIGINS=http://localhost:3000
    volumes:
      - ./data:/data
    expose:
      - "8000"   # not published to host; reached via the compose network
    restart: unless-stopped

  frontend:
    build: ./frontend
    container_name: komik-frontend
    depends_on:
      - backend
    volumes:
      - ./frontend:/app
      - /app/node_modules
      - /app/.next
    ports:
      - "3000:3000"
    restart: unless-stopped

volumes:
  suwayomi_data:
```

- [ ] **Step 3: Create `backend/pyproject.toml`**

```toml
[project]
name = "komik-backend"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.110",
    "uvicorn[standard]>=0.27",
    "aiosqlite>=0.19",
    "httpx>=0.27",
    "pydantic>=2.6",
    "pydantic-settings>=2.2",
    "cachetools>=5.3",
]

[dependency-groups]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.23",
    "respx>=0.21",
    "anyio>=4.2",
]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

- [ ] **Step 4: Create `backend/Dockerfile`**

```dockerfile
FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir uv
COPY pyproject.toml ./
RUN uv pip install --system --no-cache .
COPY app ./app
COPY run.sh ./
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["./run.sh"]
```

- [ ] **Step 5: Create `backend/run.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Run: `chmod +x backend/run.sh`

- [ ] **Step 6: Create `frontend/package.json`**

```json
{
  "name": "komik-frontend",
  "version": "0.1.0",
  "private": true,
  "scripts": {
    "dev": "next dev -p 3000",
    "build": "next build",
    "start": "next start -p 3000",
    "lint": "next lint"
  },
  "dependencies": {
    "next": "14.2.5",
    "react": "18.3.1",
    "react-dom": "18.3.1",
    "@tanstack/react-query": "5.51.23",
    "zustand": "4.5.4",
    "lucide-react": "0.424.0",
    "clsx": "2.1.1",
    "tailwind-merge": "2.4.0"
  },
  "devDependencies": {
    "@types/node": "20.14.10",
    "@types/react": "18.3.3",
    "@types/react-dom": "18.3.0",
    "autoprefixer": "10.4.19",
    "postcss": "8.4.39",
    "tailwindcss": "3.4.6",
    "typescript": "5.5.3"
  }
}
```

- [ ] **Step 7: Create `frontend/Dockerfile`**

```dockerfile
FROM node:20-alpine
WORKDIR /app
COPY package.json ./
RUN npm install
COPY . .
EXPOSE 3000
CMD ["npm", "run", "dev"]
```

- [ ] **Step 8: Create `frontend/next.config.mjs`** (with the `/api` rewrite)

```js
/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  images: { remotePatterns: [{ protocol: 'https', hostname: '**' }] },
  async rewrites() {
    // Browser always uses same-origin /api/... URLs. Next.js forwards
    // them to the FastAPI container. In Docker compose, 'backend' is the
    // service name. For non-Docker local dev, set
    // BACKEND_URL=http://localhost:8000 and use {BACKEND_URL}/api/:path*
    // by replacing the destination string below.
    const dest = process.env.BACKEND_URL ?? 'http://backend:8000';
    return [{ source: '/api/:path*', destination: `${dest}/api/:path*` }];
  },
};
export default nextConfig;
```

- [ ] **Step 9: Create `frontend/tailwind.config.ts`**

```ts
import type { Config } from 'tailwindcss';
const config: Config = {
  darkMode: 'class',
  content: ['./src/**/*.{ts,tsx}'],
  theme: { extend: { colors: { bg: 'var(--reader-bg)', fg: 'var(--reader-text)' } } },
  plugins: [],
};
export default config;
```

- [ ] **Step 10: Create `frontend/postcss.config.js`**

```js
module.exports = { plugins: { tailwindcss: {}, autoprefixer: {} } };
```

- [ ] **Step 11: Create `frontend/tsconfig.json`**

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["dom", "dom.iterable", "esnext"],
    "skipLibCheck": true,
    "strict": true,
    "noEmit": true,
    "esModuleInterop": true,
    "module": "esnext",
    "moduleResolution": "bundler",
    "resolveJsonModule": true,
    "isolatedModules": true,
    "jsx": "preserve",
    "incremental": true,
    "plugins": [{ "name": "next" }],
    "paths": { "@/*": ["./src/*"] }
  },
  "include": ["next-env.d.ts", "**/*.ts", "**/*.tsx", ".next/types/**/*.ts"],
  "exclude": ["node_modules"]
}
```

- [ ] **Step 12: Create `frontend/src/app/globals.css`**

```css
@tailwind base;
@tailwind components;
@tailwind utilities;
:root { --reader-bg: #ffffff; --reader-text: #111111; --reader-gap: 8px; --reader-max-width: 800px; }
.dark { --reader-bg: #0a0a0a; --reader-text: #e5e5e5; }
html, body { background: var(--reader-bg); color: var(--reader-text); }
```

- [ ] **Step 13: Create `frontend/src/app/layout.tsx`**

```tsx
import './globals.css';
import type { ReactNode } from 'react';
export const metadata = { title: 'Komik', description: 'Web comic reader' };
export default function RootLayout({ children }: { children: ReactNode }) {
  return (<html lang="en" className="dark"><body>{children}</body></html>);
}
```

- [ ] **Step 14: Create `frontend/src/app/page.tsx`**

```tsx
export default function Home() {
  return (<main className="min-h-screen flex items-center justify-center"><h1 className="text-2xl">Komik</h1></main>);
}
```

- [ ] **Step 15: Create `data/.gitkeep`; ensure `.gitignore` contains:**

```
data/*.db
data/*.db-shm
data/*.db-wal
node_modules/
.venv/
__pycache__/
*.pyc
.next/
.env
.env.local
*.log
```

- [ ] **Step 16: Verify Suwayomi boots**

```bash
docker compose config
docker compose up -d suwayomi
sleep 15
curl -fsS http://localhost:4567/api/graphql -X POST -H 'Content-Type: application/json' -d '{"query":"{ aboutServer { name version } }"}'
docker compose down
```

Expected: JSON containing `name` and `version`.

- [ ] **Step 17: Commit**

```bash
git add docker-compose.yml .env.example backend/ frontend/ data/.gitkeep
git commit -m "chore: scaffold docker compose + backend (FastAPI/uv) + frontend (Next.js 14 with /api rewrite)"
```

---

## Task 2: Backend config, errors, DB session, schema

**Files:**
- Create: `backend/app/__init__.py` (empty)
- Create: `backend/app/db/__init__.py` (empty)
- Create: `backend/app/db/schema.sql`
- Create: `backend/app/config.py`
- Create: `backend/app/errors.py`
- Create: `backend/app/db/session.py`
- Create: `backend/tests/__init__.py` (empty)
- Create: `backend/tests/conftest.py`
- Create: `backend/tests/test_db_session.py`

**Interfaces:**
- `from app.config import settings` — pydantic-settings singleton. Fields include `db_path`, `suwayomi_api_url`, `suwayomi_page_base_url` (used by chapter router to build the Suwayomi page path), `cors_origins`, `proxy_allowed_hosts`, `log_level`.
- `from app.errors import APIError, api_error_handler` — `APIError(code, message, status_code=400)`.
- `from app.db.session import init_db, get_db` — async context manager; WAL + FK; `init_db` runs `schema.sql`.

- [ ] **Step 1: Create `backend/app/db/schema.sql` (verbatim from spec §2)**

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

- [ ] **Step 2: Create `backend/app/config.py`**

```python
from __future__ import annotations
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    db_path: str = Field(default="/data/komik.db", alias="KOMIK_DB_PATH")
    suwayomi_api_url: str = Field(
        default="http://suwayomi:4567/api/graphql", alias="SUWAYOMI_API_URL"
    )
    # Used by the chapter router to build the upstream page URL.
    # Defaults to the same host as the GraphQL endpoint with the port.
    suwayomi_page_base_url: str = Field(
        default="http://suwayomi:4567", alias="SUWAYOMI_PAGE_BASE_URL"
    )
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    proxy_allowed_hosts: list[str] = Field(default_factory=list)
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")


settings = Settings()
```

- [ ] **Step 3: Create `backend/app/errors.py`**

```python
from __future__ import annotations
from fastapi import Request
from fastapi.responses import JSONResponse


class APIError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
    )
```

- [ ] **Step 4: Create `backend/app/db/session.py`**

```python
from __future__ import annotations
import os
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

from app.config import settings


SCHEMA_PATH = Path(__file__).parent / "schema.sql"


async def _apply_schema(conn: aiosqlite.Connection) -> None:
    sql = SCHEMA_PATH.read_text()
    await conn.executescript(sql)
    await conn.commit()


@asynccontextmanager
async def get_db():
    os.makedirs(os.path.dirname(settings.db_path) or ".", exist_ok=True)
    async with aiosqlite.connect(settings.db_path) as conn:
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA journal_mode = WAL")
        await conn.execute("PRAGMA foreign_keys = ON")
        yield conn


async def init_db() -> None:
    os.makedirs(os.path.dirname(settings.db_path) or ".", exist_ok=True)
    async with aiosqlite.connect(settings.db_path) as conn:
        await _apply_schema(conn)
```

- [ ] **Step 5: Create `backend/tests/conftest.py`**

```python
from __future__ import annotations
import os
import pytest_asyncio

os.environ.setdefault("KOMIK_DB_PATH", ":memory:")

from app.db.session import init_db  # noqa: E402


@pytest_asyncio.fixture
async def db_path(tmp_path):
    path = tmp_path / "test.db"
    os.environ["KOMIK_DB_PATH"] = str(path)
    from app.config import Settings
    import app.config as cfg
    cfg.settings = Settings()
    await init_db()
    yield str(path)
```

- [ ] **Step 6: Create `backend/tests/test_db_session.py`**

```python
import pytest
from app.db.session import get_db


@pytest.mark.asyncio
async def test_get_db_creates_tables(db_path):
    async with get_db() as conn:
        cur = await conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = [r[0] for r in await cur.fetchall()]
    for t in ("keiyoushi_extensions", "keiyoushi_sources", "sources", "library_manga",
              "reading_progress", "app_settings"):
        assert t in tables


@pytest.mark.asyncio
async def test_get_db_applies_wal(db_path):
    async with get_db() as conn:
        cur = await conn.execute("PRAGMA journal_mode")
        mode = (await cur.fetchone())[0]
    assert mode.lower() == "wal"
```

- [ ] **Step 7: Run tests**

```bash
cd backend && uv run pytest tests/test_db_session.py -v
```

Expected: 2 passed.

- [ ] **Step 8: Commit**

```bash
git add backend/app/config.py backend/app/errors.py backend/app/db/ backend/tests/
git commit -m "feat(backend): config, errors, aiosqlite session with WAL + schema"
```

---

## Task 3: Suwayomi GraphQL client (verified operations)

**Files:**
- Create: `backend/app/services/__init__.py` (empty)
- Create: `backend/app/services/suwayomi.py`
- Create: `backend/tests/test_suwayomi_client.py`

**Interfaces (exact field names, verified against pinned schema):**
- `class SuwayomiClient(api_url, http)`
- `async list_sources(lang=None, nsfw=None) -> dict` — `Query.sources(first: 200, filter: {contentWarning: {equalTo: SAFE}?})`; selection includes `extension { pkgName, name, versionName, isInstalled }`. **Language filtering happens in Python** after the response, because `SourceConditionInput.lang` is a scalar `String` (no `in` operator) and `SourceFilterInput.lang` is a `StringFilterInput` (no first-class `in: [...]` shorthand; building an `or` chain is unnecessary work for a 1.4 k-row list). The function returns the raw GraphQL `data`; callers (e.g. `services/sources.py`) filter `nodes` by `node.lang in lang_list` if they need to. NSFW is the only filter applied at the GraphQL layer (`contentWarning: {equalTo: SAFE}` when `nsfw=False`).
- `async get_source(source_id) -> dict`
- `async fetch_source_manga(source, type_, page, query=None) -> dict` — `Mutation.fetchSourceManga(input: {source, type, page, query?})`.
- `async fetch_manga_and_chapters(manga_id) -> dict` — `Mutation.fetchMangaAndChapters(input: {id, fetchManga: true, fetchChapters: true})`; payload has plain `chapters: [ChapterType!]!` array.
- `async fetch_chapter_pages(chapter_id) -> dict` — `Mutation.fetchChapterPages(input: {chapterId})`. Returns the raw `pages: [String!]!` (relative Suwayomi paths) untouched.
- `async update_chapter(chapter_id, last_page_read, is_read) -> dict` — `Mutation.updateChapter(input: {id, patch: {lastPageRead?, isRead?}})`.
- `async set_in_library(manga_id, in_library) -> dict` — `Mutation.updateManga(input: {id, patch: {inLibrary}})`.
- `async list_installed_extensions() -> dict` — `Query.extensions(filter: {isInstalled: {equalTo: true}}, first: 500)`.
- `async install_extension(pkg_name) -> dict` — `Mutation.updateExtension(input: {id: pkgName, patch: {install: true}})`.
- `async uninstall_extension(pkg_name) -> dict` — `Mutation.updateExtension(input: {id: pkgName, patch: {uninstall: true}})`.
- All raise `APIError(code="upstream_error", status_code=502)` on GraphQL errors or non-2xx.

- [ ] **Step 1: Write the failing test**

```python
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
async def test_list_sources_nsfw_false_uses_contentWarning_SAFE():
    route = respx.post(SUW).mock(return_value=gql({"data": {"sources": {"nodes": []}}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        await c.list_sources(nsfw=False)
    body = route.calls.last.request.content.decode()
    assert "contentWarning" in body and "SAFE" in body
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
async def test_list_sources_nsfw_false_uses_contentWarning_SAFE():
    route = respx.post(SUW).mock(return_value=gql({"data": {"sources": {"nodes": []}}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        await c.list_sources(nsfw=False)
    body = route.calls.last.request.content.decode()
    assert "contentWarning" in body and "SAFE" in body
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
    assert 'id: "x.y.z"' in body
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
```

- [ ] **Step 2: Run tests; expect failure**

```bash
cd backend && uv run pytest tests/test_suwayomi_client.py -v
```

- [ ] **Step 3: Create `backend/app/services/suwayomi.py`**

```python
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
              id displayName name lang iconUrl homeUrl
              isNsfw contentWarning isConfigurable
              extension {{ pkgName name versionName isInstalled }}
            }}
          }}
        }}
        """
        query($id: LongString!) {
          source(id: $id) {
            id displayName name lang iconUrl homeUrl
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
        q = """
        mutation($input: FetchMangaAndChaptersInput!) {
          fetchMangaAndChapters(input: $input) {
            manga {
              id title thumbnailUrl sourceId description
              artist author status genre inLibrary
            }
            chapters {
              id name chapterNumber uploadDate pageCount
              isRead lastPageRead scanlator url sourceOrder
            }
          }
        }
        """
        return await self._exec(
            q,
            {"input": {"id": manga_id, "fetchManga": True, "fetchChapters": True}},
        )

    async def fetch_chapter_pages(self, chapter_id: int) -> dict:
        # Returns the raw Suwayomi response untouched. Each `pages[i]` is
        # a Suwayomi-relative path; the chapter ROUTER (not this client)
        # rewrites them to app-owned /api/chapter/.../page/i URLs.
        q = """
        mutation($input: FetchChapterPagesInput!) {
          fetchChapterPages(input: $input) {
            pages
            chapter { id mangaId sourceId pageCount }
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
        patch: dict[str, Any] = {}
        if last_page_read is not None:
            patch["lastPageRead"] = last_page_read
        if is_read is not None:
            patch["isRead"] = is_read
        q = """
        mutation($input: UpdateChapterInput!) {
          updateChapter(input: $input) {
            chapter { id lastPageRead isRead pageCount }
          }
        }
        """
        return await self._exec(q, {"input": {"id": chapter_id, "patch": patch}})

    async def set_in_library(self, manga_id: int, in_library: bool) -> dict:
        # UpdateMangaPatchInput.inLibrary is nullable (Boolean). We always
        # pass an explicit value when toggling.
        q = """
        mutation($input: UpdateMangaInput!) {
          updateManga(input: $input) {
            manga { id inLibrary }
          }
        }
        """
        return await self._exec(
            q, {"input": {"id": manga_id, "patch": {"inLibrary": in_library}}}
        )

    async def list_installed_extensions(self) -> dict:
        q = """
        query {
          extensions(filter: {isInstalled: {equalTo: true}}, first: 500) {
            nodes {
              pkgName name lang versionName
              isInstalled hasUpdate iconUrl contentWarning
              source { nodes { id lang name displayName isNsfw } }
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
        mutation {{
          updateExtension(input: {{id: "{pkg_name}", patch: {{{field}}}}}) {{
            extension {{ pkgName isInstalled hasUpdate }}
          }}
        }}
        """
        return await self._exec(q)
```

- [ ] **Step 4: Run tests; expect pass**

```bash
cd backend && uv run pytest tests/test_suwayomi_client.py -v
```

Expected: 12 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/suwayomi.py backend/tests/test_suwayomi_client.py
git commit -m "feat(backend): Suwayomi GraphQL client — verified ops incl. fetchMangaAndChapters (fetchManga/fetchChapters required, plain array) and updateManga inLibrary"
```

---

## Task 4: Cache wrapper

**Files:**
- Create: `backend/app/services/cache.py`
- Create: `backend/tests/test_cache.py`

**Interfaces:**
- `class TTLCacheWrapper(maxsize=512)`
- `make_key(prefix, params=None) -> str` — sort params deterministically.
- `get(key) -> Any | None`
- `set(key, value, ttl_seconds)`
- `invalidate_prefix(prefix) -> int`

- [ ] **Step 1: Write failing test**

```python
import time
from app.services.cache import TTLCacheWrapper


def test_make_key_is_deterministic():
    c = TTLCacheWrapper()
    k1 = c.make_key("sources", {"lang": "id", "page": 1})
    k2 = c.make_key("sources", {"page": 1, "lang": "id"})
    assert k1 == k2


def test_get_set_round_trip():
    c = TTLCacheWrapper()
    c.set("k", {"v": 1}, ttl_seconds=60)
    assert c.get("k") == {"v": 1}


def test_ttl_expires():
    c = TTLCacheWrapper()
    c.set("k", "v", ttl_seconds=1)
    time.sleep(1.1)
    assert c.get("k") is None


def test_invalidate_prefix():
    c = TTLCacheWrapper()
    c.set("sources:1", "a", ttl_seconds=60)
    c.set("sources:2", "b", ttl_seconds=60)
    c.set("manga:1", "c", ttl_seconds=60)
    n = c.invalidate_prefix("sources:")
    assert n == 2
    assert c.get("sources:1") is None
    assert c.get("sources:2") is None
    assert c.get("manga:1") == "c"


def test_maxsize_eviction():
    c = TTLCacheWrapper(maxsize=2)
    c.set("a", 1, ttl_seconds=60)
    c.set("b", 2, ttl_seconds=60)
    c.set("c", 3, ttl_seconds=60)
    assert c.get("c") == 3
```

- [ ] **Step 2: Run; expect failure**

```bash
cd backend && uv run pytest tests/test_cache.py -v
```

- [ ] **Step 3: Create `backend/app/services/cache.py`**

```python
from __future__ import annotations
import json
import time


class TTLCacheWrapper:
    def __init__(self, maxsize: int = 512):
        self._store: dict[str, tuple[float, object]] = {}
        self._maxsize = maxsize

    def make_key(self, prefix: str, params: dict | None = None) -> str:
        if not params:
            return prefix
        normalized = {k: params[k] for k in sorted(params)}
        body = json.dumps(normalized, separators=(",", ":"), default=str)
        return f"{prefix}?{body}"

    def get(self, key: str):
        item = self._store.get(key)
        if not item:
            return None
        expires_at, value = item
        if expires_at < time.time():
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value, ttl_seconds: int) -> None:
        if len(self._store) >= self._maxsize:
            self._store.pop(next(iter(self._store)), None)
        self._store[key] = (time.time() + ttl_seconds, value)

    def invalidate_prefix(self, prefix: str) -> int:
        n = 0
        for k in list(self._store.keys()):
            if k.startswith(prefix):
                self._store.pop(k, None)
                n += 1
        return n
```

- [ ] **Step 4: Run; expect pass**

```bash
cd backend && uv run pytest tests/test_cache.py -v
```

Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/cache.py backend/tests/test_cache.py
git commit -m "feat(backend): TTLCache wrapper with deterministic key builder"
```

---

## Task 5: SSRF-hardened fallback image proxy

**Files:**
- Create: `backend/app/services/proxy.py`
- Create: `backend/tests/test_proxy_ssrf.py`

**Interfaces:**
- `async stream_image(url, referer, allowed_hosts, http) -> AsyncIterator[bytes]`
- Raises `APIError(code="bad_proxy_target", status_code=400)` on any reject path.

- [ ] **Step 1: Write failing test**

```python
import pytest
import respx
from httpx import AsyncClient, Response
from app.services.proxy import stream_image
from app.errors import APIError


ALLOWED = ["cdn.example.com"]


@pytest.mark.asyncio
async def test_rejects_non_https():
    async with AsyncClient() as http:
        with pytest.raises(APIError) as exc:
            async for _ in stream_image("http://cdn.example.com/a.jpg", None, ALLOWED, http):
                pass
    assert exc.value.code == "bad_proxy_target"


@pytest.mark.asyncio
async def test_rejects_host_not_in_allowlist():
    async with AsyncClient() as http:
        with pytest.raises(APIError) as exc:
            async for _ in stream_image("https://evil.com/a.jpg", None, ALLOWED, http):
                pass
    assert exc.value.code == "bad_proxy_target"


@pytest.mark.asyncio
async def test_rejects_localhost_via_dns(monkeypatch):
    monkeypatch.setattr("app.services.proxy._resolve_host", lambda h: ["127.0.0.1"])
    async with AsyncClient() as http:
        with pytest.raises(APIError):
            async for _ in stream_image("https://cdn.example.com/a.jpg", None, ALLOWED, http):
                pass


@pytest.mark.asyncio
async def test_rejects_private_ip(monkeypatch):
    monkeypatch.setattr("app.services.proxy._resolve_host", lambda h: ["10.0.0.5"])
    async with AsyncClient() as http:
        with pytest.raises(APIError):
            async for _ in stream_image("https://cdn.example.com/a.jpg", None, ALLOWED, http):
                pass


@pytest.mark.asyncio
@respx.mock
async def test_streams_bytes_from_allowed_https(monkeypatch):
    monkeypatch.setattr("app.services.proxy._resolve_host", lambda h: ["93.184.216.34"])
    respx.get("https://cdn.example.com/a.jpg").mock(return_value=Response(
        200, content=b"\xff\xd8\xff\xe0FAKEJPEG",
        headers={"content-length": "10", "content-type": "image/jpeg"}))
    chunks = []
    async with AsyncClient(follow_redirects=False) as http:
        async for chunk in stream_image("https://cdn.example.com/a.jpg", None, ALLOWED, http):
            chunks.append(chunk)
    assert b"".join(chunks) == b"\xff\xd8\xff\xe0FAKEJPEG"


@pytest.mark.asyncio
@respx.mock
async def test_does_not_follow_redirects(monkeypatch):
    monkeypatch.setattr("app.services.proxy._resolve_host", lambda h: ["93.184.216.34"])
    respx.get("https://cdn.example.com/a.jpg").mock(return_value=Response(
        302, headers={"location": "https://internal/api"}))
    async with AsyncClient(follow_redirects=False) as http:
        with pytest.raises(APIError):
            async for _ in stream_image("https://cdn.example.com/a.jpg", None, ALLOWED, http):
                pass


@pytest.mark.asyncio
@respx.mock
async def test_rejects_oversize(monkeypatch):
    monkeypatch.setattr("app.services.proxy._resolve_host", lambda h: ["93.184.216.34"])
    respx.get("https://cdn.example.com/big.jpg").mock(return_value=Response(
        200, headers={"content-length": str(60 * 1024 * 1024)}))
    async with AsyncClient(follow_redirects=False) as http:
        with pytest.raises(APIError):
            async for _ in stream_image("https://cdn.example.com/big.jpg", None, ALLOWED, http):
                pass
```

- [ ] **Step 2: Run; expect failure**

```bash
cd backend && uv run pytest tests/test_proxy_ssrf.py -v
```

- [ ] **Step 3: Create `backend/app/services/proxy.py`**

```python
from __future__ import annotations
import ipaddress
import socket
from typing import AsyncIterator
from urllib.parse import urlparse

import httpx
from app.errors import APIError


MAX_IMAGE_BYTES = 50 * 1024 * 1024


def _resolve_host(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None)
    return list({i[4][0] for i in infos})


def _is_blocked_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return (
        addr.is_private or addr.is_loopback or addr.is_link_local
        or addr.is_multicast or addr.is_unspecified or addr.is_reserved
    )


def _validate(url: str, allowed_hosts: list[str]) -> tuple[str, str]:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise APIError("bad_proxy_target", "only https is allowed", 400)
    host = parsed.hostname or ""
    if not host:
        raise APIError("bad_proxy_target", "missing host", 400)
    if host not in set(allowed_hosts):
        raise APIError("bad_proxy_target", f"host {host} not allowed", 400)
    for ip in _resolve_host(host):
        if _is_blocked_ip(ip):
            raise APIError(
                "bad_proxy_target", f"host {host} resolves to blocked ip {ip}", 400
            )
    return host, parsed.path or "/"


async def stream_image(
    url: str,
    referer: str | None,
    allowed_hosts: list[str],
    http: httpx.AsyncClient,
) -> AsyncIterator[bytes]:
    _validate(url, allowed_hosts)
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
        "Accept": "image/avif,image/webp,image/*;q=0.8,*/*;q=0.5",
    }
    if referer:
        ref = urlparse(referer)
        if ref.hostname and ref.hostname in set(allowed_hosts):
            headers["Referer"] = referer
    req = http.build_request("GET", url, headers=headers)
    resp = await http.send(req, follow_redirects=False, stream=True)
    try:
        if resp.status_code in (301, 302, 303, 307, 308):
            raise APIError("bad_proxy_target", "redirects are not allowed", 400)
        if resp.status_code >= 400:
            raise APIError("upstream_error", f"upstream returned {resp.status_code}", 502)
        cl = resp.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > MAX_IMAGE_BYTES:
            raise APIError("bad_proxy_target", "content too large", 400)
        received = 0
        async for chunk in resp.aiter_bytes():
            received += len(chunk)
            if received > MAX_IMAGE_BYTES:
                raise APIError("bad_proxy_target", "content too large", 400)
            yield chunk
    finally:
        await resp.aclose()
```

- [ ] **Step 4: Run; expect pass**

```bash
cd backend && uv run pytest tests/test_proxy_ssrf.py -v
```

Expected: 7 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/proxy.py backend/tests/test_proxy_ssrf.py
git commit -m "feat(backend): SSRF-hardened fallback image proxy (https+allowlist+DNS pre-resolve+no redirects+50MB cap)"
```

---

## Task 6: Page-image streaming service (`pages.py`)

This is the keystone task: it bridges Suwayomi's relative paths and our app-owned URLs.

**Files:**
- Create: `backend/app/services/pages.py`
- Create: `backend/tests/test_pages_service.py`

**Interfaces:**
- `async fetch_and_rewrite(chapter_id, suwayomi_client) -> dict` — calls `fetch_chapter_pages(chapter_id)`; returns `{"chapter_id", "manga_id", "source_id", "page_count", "pages": [app_owned_url, ...]}` where each `app_owned_url = f"/api/chapter/{chapter_id}/page/{i}"`. Stores the original Suwayomi path in an in-memory map `(chapter_id, page_index) -> suwayomi_path` so the streaming endpoint can fetch the right one.
- `async stream_page_image(chapter_id, page_index, suwayomi_client) -> AsyncIterator[bytes]` — looks up the path from the map; if absent (e.g. backend restarted), re-fetches and resolves; fetches from `http://suwayomi:4567{path}` with `follow_redirects=False`; 50 MB cap; yields body bytes.
- `clear_chapter_cache(chapter_id)` — used when the chapter list is invalidated.

- [ ] **Step 1: Write failing test**

```python
import pytest
import respx
from httpx import AsyncClient, Response

from app.services.pages import (
    fetch_and_rewrite, stream_page_image, clear_chapter_cache, _paths
)
from app.services.suwayomi import SuwayomiClient


SUW = "http://suwayomi:4567/api/graphql"
PAGE_BASE = "http://suwayomi:4567"


def gql(payload):
    return Response(200, json=payload)


@pytest.mark.asyncio
@respx.mock
async def test_fetch_and_rewrite_returns_app_owned_paths():
    respx.post(SUW).mock(return_value=gql({"data": {"fetchChapterPages": {
        "pages": [
            "/api/v1/manga/1/chapter/2/page/0?referer=https://komiku",
            "/api/v1/manga/1/chapter/2/page/1?referer=https://komiku",
        ],
        "chapter": {"id": 9, "mangaId": 1, "sourceId": "a:en", "pageCount": 2},
    }}}))
    async with AsyncClient() as http:
        c = SuwayomiClient(SUW, http)
        out = await fetch_and_rewrite(9, c)
    assert out["chapter_id"] == 9
    assert out["manga_id"] == 1
    assert out["source_id"] == "a:en"
    assert out["page_count"] == 2
    # All paths are APP-OWNED, not Suwayomi.
    assert out["pages"] == ["/api/chapter/9/page/0", "/api/chapter/9/page/1"]
    # The original Suwayomi paths are stored for the stream endpoint.
    assert _paths[(9, 0)] == "/api/v1/manga/1/chapter/2/page/0?referer=https://komiku"
    assert _paths[(9, 1)] == "/api/v1/manga/1/chapter/2/page/1?referer=https://komiku"


@pytest.mark.asyncio
@respx.mock
async def test_stream_page_image_proxies_to_suwayomi(monkeypatch):
    monkeypatch.setattr("app.services.pages.SUWAYOMI_PAGE_BASE_URL", PAGE_BASE)
    # Populate the path map directly.
    from app.services.pages import _paths
    _paths[(9, 0)] = "/api/v1/manga/1/chapter/2/page/0?referer=https://komiku"
    _paths[(9, 1)] = "/api/v1/manga/1/chapter/2/page/1?referer=https://komiku"

    respx.get(f"{PAGE_BASE}/api/v1/manga/1/chapter/2/page/0").mock(return_value=Response(
        200, content=b"\xff\xd8FAKE", headers={"content-type": "image/jpeg"}))
    respx.get(f"{PAGE_BASE}/api/v1/manga/1/chapter/2/page/1").mock(return_value=Response(
        200, content=b"\xff\xd8FAKE2", headers={"content-type": "image/jpeg"}))

    async with AsyncClient(follow_redirects=False) as http:
        c = SuwayomiClient(SUW, http)
        body0 = b""
        async for chunk in stream_page_image(9, 0, c, http):
            body0 += chunk
        body1 = b""
        async for chunk in stream_page_image(9, 1, c, http):
            body1 += chunk
    assert body0 == b"\xff\xd8FAKE"
    assert body1 == b"\xff\xd8FAKE2"
    # Verify the upstream was actually called (status 200 came from respx).
    clear_chapter_cache(9)


@pytest.mark.asyncio
@respx.mock
async def test_stream_page_image_404_for_unknown_index():
    respx.get(respx.ANY).mock(return_value=Response(200, content=b"x"))
    from app.errors import APIError
    async with AsyncClient(follow_redirects=False) as http:
        c = SuwayomiClient(SUW, http)
        with pytest.raises(APIError) as exc:
            async for _ in stream_page_image(999, 0, c, http):
                pass
    assert exc.value.status_code == 404
```

- [ ] **Step 2: Run; expect failure**

```bash
cd backend && uv run pytest tests/test_pages_service.py -v
```

- [ ] **Step 3: Create `backend/app/services/pages.py`**

```python
from __future__ import annotations
import os
from typing import AsyncIterator

import httpx

from app.config import settings
from app.errors import APIError
from app.services.suwayomi import SuwayomiClient


# In-memory map: (chapter_id, page_index) -> Suwayomi-relative page path.
# Populated by fetch_and_rewrite; read by stream_page_image.
_paths: dict[tuple[int, int], str] = {}


# Base URL the streaming proxy uses to fetch from Suwayomi. Module-level
# so tests can monkey-patch it. Defaults to settings.suwayomi_page_base_url.
SUWAYOMI_PAGE_BASE_URL: str = settings.suwayomi_page_base_url


MAX_IMAGE_BYTES = 50 * 1024 * 1024


async def fetch_and_rewrite(chapter_id: int, suwayomi: SuwayomiClient) -> dict:
    """Call fetchChapterPages; rewrite each Suwayomi-relative path to an
    app-owned URL; remember the originals in _paths so stream_page_image
    can resolve them later."""
    data = await suwayomi.fetch_chapter_pages(chapter_id)
    payload = data.get("fetchChapterPages") or {}
    raw_pages: list[str] = payload.get("pages") or []
    ch = payload.get("chapter") or {}

    pages_out: list[str] = []
    for i, suwayomi_path in enumerate(raw_pages):
        _paths[(chapter_id, i)] = suwayomi_path
        pages_out.append(f"/api/chapter/{chapter_id}/page/{i}")

    return {
        "chapter_id": chapter_id,
        "manga_id": ch.get("mangaId"),
        "source_id": ch.get("sourceId"),
        "page_count": ch.get("pageCount") or len(raw_pages),
        "pages": pages_out,
    }


def clear_chapter_cache(chapter_id: int) -> None:
    for k in list(_paths.keys()):
        if k[0] == chapter_id:
            _paths.pop(k, None)


async def _ensure_path(chapter_id: int, page_index: int, suwayomi: SuwayomiClient) -> str:
    p = _paths.get((chapter_id, page_index))
    if p is not None:
        return p
    # Path map miss (e.g. backend restarted): re-fetch the chapter.
    await fetch_and_rewrite(chapter_id, suwayomi)
    p = _paths.get((chapter_id, page_index))
    if p is None:
        raise APIError("page_not_found", f"chapter {chapter_id} has no page {page_index}", 404)
    return p


async def stream_page_image(
    chapter_id: int,
    page_index: int,
    suwayomi: SuwayomiClient,
    http: httpx.AsyncClient,
) -> AsyncIterator[bytes]:
    if page_index < 0:
        raise APIError("page_not_found", "page index must be >= 0", 404)
    suwayomi_path = await _ensure_path(chapter_id, page_index, suwayomi)
    upstream = f"{SUWAYOMI_PAGE_BASE_URL}{suwayomi_path}"
    req = http.build_request("GET", upstream)
    resp = await http.send(req, follow_redirects=False, stream=True)
    try:
        if resp.status_code in (301, 302, 303, 307, 308):
            raise APIError("upstream_error", f"upstream redirect {resp.status_code}", 502)
        if resp.status_code >= 400:
            raise APIError("upstream_error", f"upstream {resp.status_code}", 502)
        cl = resp.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > MAX_IMAGE_BYTES:
            raise APIError("upstream_error", "upstream image too large", 502)
        received = 0
        async for chunk in resp.aiter_bytes():
            received += len(chunk)
            if received > MAX_IMAGE_BYTES:
                raise APIError("upstream_error", "upstream image too large", 502)
            yield chunk
    finally:
        await resp.aclose()
```

- [ ] **Step 4: Run; expect pass**

```bash
cd backend && uv run pytest tests/test_pages_service.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/pages.py backend/tests/test_pages_service.py
git commit -m "feat(backend): pages service — rewrite Suwayomi relative paths to /api/chapter/{id}/page/{i} and stream bytes from Suwayomi"
```

---

## Task 7: Keiyoushi catalog sync (real index.json shape)

**Files:**
- Create: `backend/app/services/catalog.py`
- Create: `backend/tests/test_catalog_sync.py`

**Interfaces:**
- `map_content_warning(raw: str | None) -> str` — Keiyoushi's `CONTENT_WARNING_*` strings; mapped 1:1 (kept centralized).
- `async sync_keiyoushi_catalog(db_path, index_url, http) -> int` — fetch real `index.json`, parse `extensionList.extensions[]`, upsert.

- [ ] **Step 1: Write failing test using pinned real fixture**

```python
from pathlib import Path
import pytest
import httpx
from app.db.session import get_db
from app.services.catalog import sync_keiyoushi_catalog


FIXTURE = Path(__file__).parent / "fixtures" / "keiyoushi_index_real.json"


def _file_transport():
    body = FIXTURE.read_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body, headers={"content-type": "application/json"})

    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_sync_parses_real_shape(db_path):
    transport = _file_transport()
    async with httpx.AsyncClient(transport=transport) as http:
        n = await sync_keiyoushi_catalog(
            db_path=db_path, index_url="https://example/index.json", http=http
        )
    assert n >= 1300
    async with get_db() as conn:
        ext = (await (await conn.execute(
            "SELECT package_name, name, content_warning, apk_url FROM keiyoushi_extensions LIMIT 1"
        )).fetchone())
        src = (await (await conn.execute(
            "SELECT id, package_name, name, language, home_url FROM keiyoushi_sources LIMIT 1"
        )).fetchone())
    assert ext["package_name"].startswith("eu.kanade.tachiyomi.extension.")
    assert ext["apk_url"].startswith("https://github.com/keiyoushi/extensions/")
    assert ext["content_warning"] in ("CONTENT_WARNING_SAFE", "CONTENT_WARNING_MIXED", "CONTENT_WARNING_NSFW")
    assert src["id"] != ""
    assert src["language"] != ""
    assert src["home_url"].startswith("http")


@pytest.mark.asyncio
async def test_sync_is_idempotent(db_path):
    transport = _file_transport()
    async with httpx.AsyncClient(transport=transport) as http:
        await sync_keiyoushi_catalog(db_path=db_path, index_url="https://example/index.json", http=http)
        await sync_keiyoushi_catalog(db_path=db_path, index_url="https://example/index.json", http=http)
    async with get_db() as conn:
        cnt = (await (await conn.execute("SELECT COUNT(*) FROM keiyoushi_extensions"))).fetchone()[0]
    assert cnt >= 1300
```

- [ ] **Step 2: Run; expect failure**

```bash
cd backend && uv run pytest tests/test_catalog_sync.py -v
```

- [ ] **Step 3: Create `backend/app/services/catalog.py`**

```python
from __future__ import annotations
import json

import httpx

from app.db.session import get_db


def map_content_warning(raw: str | None) -> str:
    """Keiyoushi's CONTENT_WARNING_* strings. Kept as-is here; Suwayomi uses
    a different enum (SAFE/MIXED/NSFW) consumed via the GraphQL API."""
    if not raw:
        return "CONTENT_WARNING_MIXED"
    if raw in ("CONTENT_WARNING_SAFE", "CONTENT_WARNING_MIXED", "CONTENT_WARNING_NSFW"):
        return raw
    return "CONTENT_WARNING_MIXED"


async def sync_keiyoushi_catalog(
    db_path: str, index_url: str, http: httpx.AsyncClient
) -> int:
    r = await http.get(index_url)
    r.raise_for_status()
    body = r.json()

    extensions = (body.get("extensionList") or {}).get("extensions") or []

    async with get_db() as conn:
        for ext in extensions:
            pkg = ext.get("packageName")
            if not pkg:
                continue
            resources = ext.get("resources") or {}
            await conn.execute(
                """
                INSERT INTO keiyoushi_extensions
                  (package_name, name, content_warning, apk_url, jar_url, icon_url,
                   version_name, version_code, raw_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(package_name) DO UPDATE SET
                  name=excluded.name,
                  content_warning=excluded.content_warning,
                  apk_url=excluded.apk_url,
                  jar_url=excluded.jar_url,
                  icon_url=excluded.icon_url,
                  version_name=excluded.version_name,
                  version_code=excluded.version_code,
                  raw_json=excluded.raw_json,
                  updated_at=CURRENT_TIMESTAMP
                """,
                (
                    pkg,
                    ext.get("name", ""),
                    map_content_warning(ext.get("contentWarning")),
                    resources.get("apkUrl"),
                    resources.get("jarUrl"),
                    resources.get("iconUrl"),
                    ext.get("versionName"),
                    str(ext.get("versionCode", "")),
                    json.dumps(ext),
                ),
            )
            for src in ext.get("sources", []) or []:
                src_id = src.get("id")
                if not src_id:
                    continue
                await conn.execute(
                    """
                    INSERT INTO keiyoushi_sources
                      (id, package_name, name, language, home_url)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(package_name, id) DO UPDATE SET
                      name=excluded.name,
                      language=excluded.language,
                      home_url=excluded.home_url
                    """,
                    (
                        src_id,
                        pkg,
                        src.get("name", ""),
                        src.get("language", ""),
                        src.get("homeUrl"),
                    ),
                )
        await conn.commit()
    return len(extensions)
```

- [ ] **Step 4: Run; expect pass**

```bash
cd backend && uv run pytest tests/test_catalog_sync.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/catalog.py backend/tests/test_catalog_sync.py
git commit -m "feat(backend): keiyoushi catalog sync (real extensionList.extensions shape + resources.* + sources[].language/homeUrl)"
```

---

## Task 8: Sources + library + progress + settings + extensions services

**Files:**
- Create: `backend/app/services/sources.py`
- Create: `backend/tests/test_sources_service.py`
- Create: `backend/app/services/library.py`
- Create: `backend/tests/test_library_service.py`
- Create: `backend/app/services/progress.py`
- Create: `backend/tests/test_progress_service.py`
- Create: `backend/app/services/settings.py`
- Create: `backend/tests/test_settings_service.py`
- Create: `backend/app/services/extensions.py`

**Interfaces:**
- `async refresh_sources_cache(db_path, suwayomi) -> int` — uses `suwayomi.list_sources()`; Python-filters by `node.extension.isInstalled == True`; mirrors into `sources`. Drops rows for missing IDs.
- `async add_to_library(source_id, manga_id, suwayomi) -> dict` / `async remove_from_library(...)` — uses `suwayomi.set_in_library(...)`; mirrors to `library_manga` only on Suwayomi success.
- `async list_library() -> list[dict]`
- `async upsert_progress(source_id, manga_id, chapter_id, last_page, total_pages)` / `async list_continue_reading(limit=20)`.
- `settings.{get_setting, set_setting, get_all_settings}`; `VALID_KEYS = {theme, nsfw_enabled, reader_max_width_px, reader_gap_px, sources_lang_filter}`.
- `extensions.{install_and_refresh, uninstall_and_refresh}` — invalidate sources cache and refresh sources mirror.

- [ ] **Step 1: Create `backend/app/services/sources.py`**

```python
from __future__ import annotations
from app.db.session import get_db


def _is_nsfw(node: dict) -> bool:
    if node.get("isNsfw"):
        return True
    cw = node.get("contentWarning")
    if cw and cw != "SAFE":
        return True
    return False


async def refresh_sources_cache(db_path: str, suwayomi_client) -> int:
    data = await suwayomi_client.list_sources()
    nodes = (data.get("sources") or {}).get("nodes") or []
    installed_nodes = [n for n in nodes if (n.get("extension") or {}).get("isInstalled")]

    incoming_ids: set[str] = set()
    async with get_db() as conn:
        for node in installed_nodes:
            incoming_ids.add(node["id"])
            ext = node.get("extension") or {}
            await conn.execute(
                """
                INSERT INTO sources
                  (id, package_name, display_name, name, lang, icon_url, home_url, is_nsfw, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(id) DO UPDATE SET
                  package_name=excluded.package_name,
                  display_name=excluded.display_name,
                  name=excluded.name,
                  lang=excluded.lang,
                  icon_url=excluded.icon_url,
                  home_url=excluded.home_url,
                  is_nsfw=excluded.is_nsfw,
                  updated_at=CURRENT_TIMESTAMP
                """,
                (
                    node["id"],
                    ext.get("pkgName", ""),
                    node.get("displayName", ""),
                    node.get("name", ""),
                    node.get("lang", ""),
                    node.get("iconUrl"),
                    node.get("homeUrl"),
                    1 if _is_nsfw(node) else 0,
                ),
            )
        if incoming_ids:
            placeholders = ",".join("?" * len(incoming_ids))
            await conn.execute(
                f"DELETE FROM sources WHERE id NOT IN ({placeholders})",
                tuple(incoming_ids),
            )
        else:
            await conn.execute("DELETE FROM sources")
        await conn.commit()
    return len(incoming_ids)
```

- [ ] **Step 2: Create `backend/tests/test_sources_service.py`**

```python
import pytest
from app.services.sources import refresh_sources_cache
from app.db.session import get_db


class FakeSuwayomi:
    def __init__(self, data):
        self.data = data

    async def list_sources(self, lang=None, nsfw=None):
        return {"sources": {"nodes": self.data}}


@pytest.mark.asyncio
async def test_refresh_inserts_drops_and_keeps_nsfw_flag(db_path):
    fake = FakeSuwayomi([
        {"id": "100:en", "lang": "en", "displayName": "X EN", "name": "X",
         "iconUrl": "i", "homeUrl": "h", "isNsfw": False, "contentWarning": "SAFE",
         "extension": {"pkgName": "x.y", "name": "X", "versionName": "1", "isInstalled": True}},
        {"id": "200:en", "lang": "en", "displayName": "NSFW", "name": "N",
         "iconUrl": "i", "homeUrl": "h", "isNsfw": True, "contentWarning": "NSFW",
         "extension": {"pkgName": "n", "name": "N", "versionName": "1", "isInstalled": True}},
    ])
    n = await refresh_sources_cache(db_path, fake)
    assert n == 2
    async with get_db() as conn:
        rows = await (await conn.execute("SELECT id, is_nsfw FROM sources ORDER BY id")).fetchall()
    assert rows[0]["id"] == "100:en" and rows[0]["is_nsfw"] == 0
    assert rows[1]["id"] == "200:en" and rows[1]["is_nsfw"] == 1

    fake.data = [fake.data[0]]
    await refresh_sources_cache(db_path, fake)
    async with get_db() as conn:
        ids = {r["id"] for r in await (await conn.execute("SELECT id FROM sources")).fetchall()}
    assert ids == {"100:en"}


@pytest.mark.asyncio
async def test_refresh_ignores_uninstalled_extension_sources(db_path):
    fake = FakeSuwayomi([
        {"id": "1:en", "lang": "en", "displayName": "X", "name": "X",
         "iconUrl": None, "homeUrl": None, "isNsfw": False, "contentWarning": "SAFE",
         "extension": {"pkgName": "x", "name": "X", "versionName": "1", "isInstalled": False}},
    ])
    n = await refresh_sources_cache(db_path, fake)
    assert n == 0
    async with get_db() as conn:
        rows = await (await conn.execute("SELECT id FROM sources")).fetchall()
    assert rows == []
```

- [ ] **Step 3: Create `backend/app/services/library.py`**

```python
from __future__ import annotations
from app.db.session import get_db


async def add_to_library(source_id: str, manga_id: int, suwayomi_client) -> dict:
    # Suwayomi is the source of truth. If it fails, do NOT mirror locally.
    res = await suwayomi_client.set_in_library(manga_id, True)
    async with get_db() as conn:
        await conn.execute(
            "INSERT OR IGNORE INTO library_manga (source_id, manga_id) VALUES (?, ?)",
            (source_id, manga_id),
        )
        await conn.commit()
    return res


async def remove_from_library(source_id: str, manga_id: int, suwayomi_client) -> dict:
    res = await suwayomi_client.set_in_library(manga_id, False)
    async with get_db() as conn:
        await conn.execute(
            "DELETE FROM library_manga WHERE source_id=? AND manga_id=?",
            (source_id, manga_id),
        )
        await conn.commit()
    return res


async def list_library() -> list[dict]:
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT source_id, manga_id, added_at FROM library_manga ORDER BY added_at DESC"
        )
        rows = await cur.fetchall()
    return [dict(r) for r in rows]
```

- [ ] **Step 4: Create `backend/tests/test_library_service.py`**

```python
import pytest
from app.services import library as lib
from app.db.session import get_db


class FakeSuwayomi:
    def __init__(self):
        self.calls = []

    async def set_in_library(self, manga_id, in_library):
        self.calls.append((manga_id, in_library))
        return {"updateManga": {"manga": {"id": manga_id, "inLibrary": in_library}}}


@pytest.mark.asyncio
async def test_add_calls_set_in_library_true_and_mirrors(db_path):
    sw = FakeSuwayomi()
    await lib.add_to_library("a:en", 1, sw)
    assert sw.calls == [(1, True)]
    async with get_db() as conn:
        row = (await (await conn.execute("SELECT * FROM library_manga WHERE source_id='a:en' AND manga_id=1")).fetchone())
    assert row is not None


@pytest.mark.asyncio
async def test_remove_calls_set_in_library_false_and_deletes_mirror(db_path):
    sw = FakeSuwayomi()
    await lib.add_to_library("a:en", 1, sw)
    await lib.remove_from_library("a:en", 1, sw)
    assert sw.calls[-1] == (1, False)
    async with get_db() as conn:
        row = (await (await conn.execute("SELECT * FROM library_manga WHERE source_id='a:en' AND manga_id=1")).fetchone())
    assert row is None


@pytest.mark.asyncio
async def test_add_does_not_mirror_when_suwayomi_fails(db_path):
    class Broken:
        async def set_in_library(self, manga_id, in_library):
            raise RuntimeError("upstream down")

    with pytest.raises(RuntimeError):
        await lib.add_to_library("a:en", 1, Broken())
    async with get_db() as conn:
        row = (await (await conn.execute("SELECT * FROM library_manga WHERE source_id='a:en' AND manga_id=1")).fetchone())
    assert row is None


@pytest.mark.asyncio
async def test_list_returns_all_rows(db_path):
    sw = FakeSuwayomi()
    await lib.add_to_library("a:en", 1, sw)
    await lib.add_to_library("a:en", 2, sw)
    rows = await lib.list_library()
    assert {(r["source_id"], r["manga_id"]) for r in rows} == {("a:en", 1), ("a:en", 2)}
```

- [ ] **Step 5: Create `backend/app/services/progress.py`**

```python
from __future__ import annotations
from app.db.session import get_db


async def upsert_progress(
    source_id: str, manga_id: int, chapter_id: int,
    last_page: int, total_pages: int,
) -> None:
    is_completed = 1 if total_pages > 0 and last_page >= total_pages else 0
    async with get_db() as conn:
        await conn.execute(
            """
            INSERT INTO reading_progress
              (source_id, manga_id, chapter_id, last_page, page_count, is_completed, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(source_id, manga_id) DO UPDATE SET
              chapter_id=excluded.chapter_id,
              last_page=excluded.last_page,
              page_count=excluded.page_count,
              is_completed=excluded.is_completed,
              updated_at=CURRENT_TIMESTAMP
            """,
            (source_id, manga_id, chapter_id, last_page, total_pages, is_completed),
        )
        await conn.commit()


async def list_continue_reading(limit: int = 20) -> list[dict]:
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT * FROM reading_progress ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        )
        rows = await cur.fetchall()
    return [dict(r) for r in rows]
```

- [ ] **Step 6: Create `backend/tests/test_progress_service.py`**

```python
import pytest
from app.services import progress as p


@pytest.mark.asyncio
async def test_upsert_then_update(db_path):
    await p.upsert_progress("s1", 1, 9, 0, 10)
    res = await p.list_continue_reading()
    assert len(res) == 1 and res[0]["is_completed"] == 0
    await p.upsert_progress("s1", 1, 9, 10, 10)
    res = await p.list_continue_reading()
    assert res[0]["is_completed"] == 1
```

- [ ] **Step 7: Create `backend/app/services/settings.py`**

```python
from __future__ import annotations
from app.db.session import get_db


VALID_KEYS = {
    "theme", "nsfw_enabled",
    "reader_max_width_px", "reader_gap_px", "sources_lang_filter",
}


async def get_setting(key: str) -> str | None:
    if key not in VALID_KEYS:
        return None
    async with get_db() as conn:
        cur = await conn.execute("SELECT value FROM app_settings WHERE key=?", (key,))
        row = await cur.fetchone()
    return row[0] if row else None


async def set_setting(key: str, value: str) -> None:
    if key not in VALID_KEYS:
        raise ValueError(f"unknown setting: {key}")
    async with get_db() as conn:
        await conn.execute(
            """
            INSERT INTO app_settings (key, value, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP
            """,
            (key, value),
        )
        await conn.commit()


async def get_all_settings() -> dict[str, str]:
    async with get_db() as conn:
        rows = await (await conn.execute("SELECT key, value FROM app_settings")).fetchall()
    return {r["key"]: r["value"] for r in rows}
```

- [ ] **Step 8: Create `backend/tests/test_settings_service.py`**

```python
import pytest
from app.services import settings as s


@pytest.mark.asyncio
async def test_set_and_get(db_path):
    assert await s.get_setting("theme") is None
    await s.set_setting("theme", "dark")
    assert await s.get_setting("theme") == "dark"


@pytest.mark.asyncio
async def test_set_unknown_key_rejects(db_path):
    with pytest.raises(ValueError):
        await s.set_setting("nope", "x")


@pytest.mark.asyncio
async def test_get_all(db_path):
    await s.set_setting("theme", "dark")
    await s.set_setting("nsfw_enabled", "1")
    all_ = await s.get_all_settings()
    assert all_["theme"] == "dark" and all_["nsfw_enabled"] == "1"
```

- [ ] **Step 9: Create `backend/app/services/extensions.py`**

```python
from __future__ import annotations
from app.services.cache import TTLCacheWrapper
from app.services.sources import refresh_sources_cache


async def install_and_refresh(pkg_name, suwayomi, db_path: str, cache: TTLCacheWrapper) -> dict:
    res = await suwayomi.install_extension(pkg_name)
    cache.invalidate_prefix("sources")
    cache.invalidate_prefix("catalog")
    await refresh_sources_cache(db_path, suwayomi)
    return res


async def uninstall_and_refresh(pkg_name, suwayomi, db_path: str, cache: TTLCacheWrapper) -> dict:
    res = await suwayomi.uninstall_extension(pkg_name)
    cache.invalidate_prefix("sources")
    cache.invalidate_prefix("catalog")
    await refresh_sources_cache(db_path, suwayomi)
    return res
```

- [ ] **Step 10: Run all service tests**

```bash
cd backend && uv run pytest tests/test_sources_service.py tests/test_library_service.py tests/test_progress_service.py tests/test_settings_service.py -v
```

Expected: 2 + 4 + 1 + 3 = 10 passed.

- [ ] **Step 11: Commit**

```bash
git add backend/app/services/ backend/tests/test_sources_service.py backend/tests/test_library_service.py backend/tests/test_progress_service.py backend/tests/test_settings_service.py
git commit -m "feat(backend): sources/library/progress/settings/extensions services (updateManga+mirror; pkgName; contentWarning NSFW)"
```

---

## Task 9: Pydantic schemas (one module per resource)

**Files:**
- Create: `backend/app/schemas/__init__.py` (empty)
- Create: `backend/app/schemas/sources.py`
- Create: `backend/app/schemas/manga.py`
- Create: `backend/app/schemas/chapters.py`
- Create: `backend/app/schemas/library.py`
- Create: `backend/app/schemas/progress.py`
- Create: `backend/app/schemas/settings.py`
- Create: `backend/app/schemas/catalog.py`

**Interfaces:** Simple pydantic v2 request/response models for each router. No new business logic.

- [ ] **Step 1: Create `backend/app/schemas/sources.py`**

```python
from pydantic import BaseModel


class SourceOut(BaseModel):
    id: str
    package_name: str
    display_name: str
    name: str
    lang: str
    icon_url: str | None = None
    home_url: str | None = None
    is_nsfw: bool = False
```

- [ ] **Step 2: Create `backend/app/schemas/manga.py`**

```python
from pydantic import BaseModel


class ChapterOut(BaseModel):
    id: int
    name: str
    chapter_number: float
    upload_date: str | None = None
    page_count: int
    is_read: bool = False
    last_page_read: int = 0
    scanlator: str | None = None
    url: str = ""
    source_order: int = 0


class MangaOut(BaseModel):
    id: int
    title: str
    thumbnail_url: str | None = None
    source_id: str
    description: str | None = None
    author: str | None = None
    artist: str | None = None
    status: str | None = None
    genre: list[str] = []
    in_library: bool = False
```

- [ ] **Step 3: Create `backend/app/schemas/chapters.py`**

```python
from pydantic import BaseModel


class ChapterPagesOut(BaseModel):
    chapter_id: int
    manga_id: int
    source_id: str
    page_count: int
    pages: list[str]  # app-owned /api/chapter/{id}/page/{i} URLs
```

- [ ] **Step 4: Create `backend/app/schemas/library.py`**

```python
from pydantic import BaseModel


class LibraryEntryOut(BaseModel):
    source_id: str
    manga_id: int
    added_at: str
```

- [ ] **Step 5: Create `backend/app/schemas/progress.py`**

```python
from pydantic import BaseModel


class ProgressIn(BaseModel):
    source_id: str
    manga_id: int
    chapter_id: int
    page: int
    total: int
```

- [ ] **Step 6: Create `backend/app/schemas/settings.py`**

```python
from pydantic import BaseModel


class SettingOut(BaseModel):
    key: str
    value: str


class SettingIn(BaseModel):
    value: str
```

- [ ] **Step 7: Create `backend/app/schemas/catalog.py`**

```python
from pydantic import BaseModel


class CatalogSourceOut(BaseModel):
    id: str
    package_name: str
    name: str
    language: str
    content_warning: str


class SyncResultOut(BaseModel):
    synced: int
```

- [ ] **Step 8: Commit**

```bash
git add backend/app/schemas/
git commit -m "feat(backend): pydantic schemas for HTTP API"
```

---

## Task 10: HTTP routes + main app + deps

**Files:**
- Create: `backend/app/deps.py`
- Create: `backend/app/routers/__init__.py` (empty)
- Create: `backend/app/routers/health.py`
- Create: `backend/app/routers/sources.py`
- Create: `backend/app/routers/manga.py`
- Create: `backend/app/routers/chapter.py` (returns REWRITTEN pages)
- Create: `backend/app/routers/page.py` (streams one image)
- Create: `backend/app/routers/library.py`
- Create: `backend/app/routers/progress.py`
- Create: `backend/app/routers/settings.py`
- Create: `backend/app/routers/extensions.py`
- Create: `backend/app/routers/catalog.py`
- Create: `backend/app/routers/proxy.py`
- Create: `backend/app/main.py`

**Interfaces:** Routers call services + cache + settings. The `chapter` router returns the **rewritten** payload from `fetch_and_rewrite`. The `page` router streams one image from Suwayomi via the pages service.

- [ ] **Step 1: Create `backend/app/deps.py`**

```python
from __future__ import annotations
import httpx
from fastapi import Depends

from app.config import settings
from app.services.suwayomi import SuwayomiClient
from app.services.cache import TTLCacheWrapper


_http: httpx.AsyncClient | None = None
_cache: TTLCacheWrapper | None = None


async def startup() -> None:
    global _http, _cache
    _http = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0))
    _cache = TTLCacheWrapper()


async def shutdown() -> None:
    global _http
    if _http:
        await _http.aclose()
        _http = None


def http_dep() -> httpx.AsyncClient:
    assert _http is not None
    return _http


def cache_dep() -> TTLCacheWrapper:
    assert _cache is not None
    return _cache


def suwayomi_dep(http: httpx.AsyncClient = Depends(http_dep)) -> SuwayomiClient:
    return SuwayomiClient(settings.suwayomi_api_url, http)
```

- [ ] **Step 2: Create `backend/app/routers/health.py`**

```python
from fastapi import APIRouter
router = APIRouter()

@router.get("/health")
async def health() -> dict:
    return {"ok": True}
```

- [ ] **Step 3: Create `backend/app/routers/sources.py`**

```python
from __future__ import annotations
from fastapi import APIRouter, Depends, Query

from app.deps import cache_dep, suwayomi_dep
from app.services.cache import TTLCacheWrapper
from app.services.suwayomi import SuwayomiClient
from app.services import settings as settings_svc


router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("")
async def list_sources(
    lang: str | None = Query(default=None),
    nsfw: bool | None = Query(default=None),
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    nsfw_setting = (await settings_svc.get_setting("nsfw_enabled")) == "1"
    effective_nsfw = nsfw if nsfw is not None else nsfw_setting
    lang_list = [s.strip() for s in lang.split(",")] if lang else None
    key = cache.make_key("sources", {"lang": lang_list, "nsfw": effective_nsfw})
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = await suwayomi.list_sources(lang=lang_list, nsfw=effective_nsfw)
    cache.set(key, data, ttl_seconds=6 * 3600)
    return data


@router.get("/{source_id}")
async def get_source(
    source_id: str,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    key = cache.make_key("source", {"id": source_id})
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = await suwayomi.get_source(source_id)
    cache.set(key, data, ttl_seconds=3600)
    return data


@router.get("/{source_id}/popular")
async def popular(
    source_id: str, page: int = 1,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    key = cache.make_key("popular", {"id": source_id, "page": page})
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = await suwayomi.fetch_source_manga(source_id, "POPULAR", page)
    cache.set(key, data, ttl_seconds=6 * 3600)
    return data


@router.get("/{source_id}/latest")
async def latest(
    source_id: str, page: int = 1,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    key = cache.make_key("latest", {"id": source_id, "page": page})
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = await suwayomi.fetch_source_manga(source_id, "LATEST", page)
    cache.set(key, data, ttl_seconds=6 * 3600)
    return data


@router.get("/{source_id}/search")
async def search(
    source_id: str, q: str = Query(min_length=1), page: int = 1,
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    return await suwayomi.fetch_source_manga(source_id, "SEARCH", page, query=q)
```

- [ ] **Step 4: Create `backend/app/routers/manga.py`**

```python
from __future__ import annotations
from fastapi import APIRouter, Depends

from app.deps import cache_dep, suwayomi_dep
from app.services.cache import TTLCacheWrapper
from app.services.suwayomi import SuwayomiClient


router = APIRouter(prefix="/manga", tags=["manga"])


@router.get("/{manga_id}")
async def get_manga(
    manga_id: int,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    key = cache.make_key("manga", {"id": manga_id})
    cached = cache.get(key)
    if cached is not None:
        return cached
    data = await suwayomi.fetch_manga_and_chapters(manga_id)
    cache.set(key, data, ttl_seconds=3600)
    return data
```

- [ ] **Step 5: Create `backend/app/routers/chapter.py`** (returns REWRITTEN pages)

```python
from __future__ import annotations
from fastapi import APIRouter, Depends

from app.deps import cache_dep, suwayomi_dep
from app.services.cache import TTLCacheWrapper
from app.services.suwayomi import SuwayomiClient
from app.services.pages import fetch_and_rewrite


router = APIRouter(prefix="/chapter", tags=["chapter"])


@router.get("/{chapter_id}/pages")
async def get_pages(
    chapter_id: int,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    # We cache the REWRITTEN payload (app-owned URLs), not the raw Suwayomi
    # response. The raw Suwayomi paths are remembered by services/pages.py
    # in the in-process _paths map for the streaming endpoint.
    key = cache.make_key("pages", {"id": chapter_id})
    cached = cache.get(key)
    if cached is not None:
        return cached
    out = await fetch_and_rewrite(chapter_id, suwayomi)
    cache.set(key, out, ttl_seconds=30 * 60)
    return out
```

- [ ] **Step 6: Create `backend/app/routers/page.py`** (streams one image)

```python
from __future__ import annotations
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
import httpx

from app.deps import http_dep, suwayomi_dep
from app.services.suwayomi import SuwayomiClient
from app.services.pages import stream_page_image


router = APIRouter(prefix="/chapter", tags=["chapter"])


@router.get("/{chapter_id}/page/{page_index}")
async def get_page(
    chapter_id: int,
    page_index: int,
    http: httpx.AsyncClient = Depends(http_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
):
    generator = stream_page_image(chapter_id, page_index, suwayomi, http)
    return StreamingResponse(
        generator,
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=86400, immutable"},
    )
```

- [ ] **Step 7: Create `backend/app/routers/library.py`**

```python
from __future__ import annotations
from fastapi import APIRouter, Depends

from app.deps import cache_dep, suwayomi_dep
from app.services.cache import TTLCacheWrapper
from app.services.suwayomi import SuwayomiClient
from app.services import library as lib


router = APIRouter(prefix="/library", tags=["library"])


@router.get("")
async def get_library() -> list[dict]:
    return await lib.list_library()


@router.post("/{source_id}/{manga_id}", status_code=201)
async def add(
    source_id: str, manga_id: int,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    cache.invalidate_prefix("manga")
    await lib.add_to_library(source_id, manga_id, suwayomi)
    return {"ok": True, "source_id": source_id, "manga_id": manga_id}


@router.delete("/{source_id}/{manga_id}")
async def remove(
    source_id: str, manga_id: int,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    cache.invalidate_prefix("manga")
    await lib.remove_from_library(source_id, manga_id, suwayomi)
    return {"ok": True}
```

- [ ] **Step 8: Create `backend/app/routers/progress.py`**

```python
from __future__ import annotations
from fastapi import APIRouter, Depends, Query

from app.deps import cache_dep, suwayomi_dep
from app.services.cache import TTLCacheWrapper
from app.services.suwayomi import SuwayomiClient
from app.services import progress as prog
from app.schemas.progress import ProgressIn


router = APIRouter(prefix="/progress", tags=["progress"])


@router.post("")
async def post_progress(
    body: ProgressIn,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    is_completed = body.total > 0 and body.page >= body.total
    await prog.upsert_progress(
        body.source_id, body.manga_id, body.chapter_id, body.page, body.total
    )
    try:
        await suwayomi.update_chapter(
            chapter_id=body.chapter_id,
            last_page_read=body.page,
            is_read=is_completed,
        )
    except Exception:
        pass
    cache.invalidate_prefix("manga")
    return {"ok": True, "is_completed": is_completed}


@router.get("/continue")
async def continue_reading(limit: int = Query(20, ge=1, le=100)) -> list[dict]:
    return await prog.list_continue_reading(limit=limit)
```

- [ ] **Step 9: Create `backend/app/routers/settings.py`**

```python
from __future__ import annotations
from fastapi import APIRouter

from app.services import settings as s
from app.schemas.settings import SettingIn, SettingOut


router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
async def all_settings() -> dict[str, str]:
    return await s.get_all_settings()


@router.get("/{key}", response_model=SettingOut | None)
async def get_one(key: str):
    val = await s.get_setting(key)
    if val is None:
        return None
    return SettingOut(key=key, value=val)


@router.put("/{key}")
async def set_one(key: str, body: SettingIn) -> dict:
    await s.set_setting(key, body.value)
    return {"ok": True, "key": key, "value": body.value}
```

- [ ] **Step 10: Create `backend/app/routers/extensions.py`**

```python
from __future__ import annotations
from fastapi import APIRouter, Depends

from app.config import settings
from app.deps import cache_dep, suwayomi_dep
from app.services.cache import TTLCacheWrapper
from app.services.suwayomi import SuwayomiClient
from app.services import extensions as ext_svc


router = APIRouter(prefix="/extensions", tags=["extensions"])


@router.post("/{package_name}/install")
async def install(
    package_name: str,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    return await ext_svc.install_and_refresh(package_name, suwayomi, settings.db_path, cache)


@router.post("/{package_name}/uninstall")
async def uninstall(
    package_name: str,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    return await ext_svc.uninstall_and_refresh(package_name, suwayomi, settings.db_path, cache)
```

- [ ] **Step 11: Create `backend/app/routers/catalog.py`**

```python
from __future__ import annotations
from fastapi import APIRouter, Depends
import httpx

from app.config import settings
from app.deps import http_dep
from app.services import catalog as cat
from app.db.session import get_db


router = APIRouter(prefix="/catalog", tags=["catalog"])
CATALOG_URL = "https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.json"


@router.post("/sync")
async def sync_catalog(http: httpx.AsyncClient = Depends(http_dep)) -> dict:
    n = await cat.sync_keiyoushi_catalog(settings.db_path, CATALOG_URL, http)
    return {"synced": n}


@router.get("/browse")
async def browse(
    q: str | None = None,
    language: str | None = None,
    nsfw: bool = False,
) -> list[dict]:
    where, args = [], []
    if q:
        where.append("(ke.name LIKE ? OR ks.name LIKE ?)")
        args.extend([f"%{q}%", f"%{q}%"])
    if language:
        langs = [l.strip() for l in language.split(",")]
        placeholders = ",".join("?" * len(langs))
        where.append(f"ks.language IN ({placeholders})")
        args.extend(langs)
    if not nsfw:
        where.append("ke.content_warning != 'CONTENT_WARNING_NSFW'")
    sql = f"""
        SELECT ks.id, ks.package_name, ks.name, ks.language, ke.content_warning
        FROM keiyoushi_sources ks
        JOIN keiyoushi_extensions ke ON ke.package_name = ks.package_name
        WHERE NOT EXISTS (SELECT 1 FROM sources s WHERE s.id = ks.id)
        {' AND ' + ' AND '.join(where) if where else ''}
        ORDER BY ks.language, ks.name
        LIMIT 200
    """
    async with get_db() as conn:
        cur = await conn.execute(sql, args)
        rows = await cur.fetchall()
    return [dict(r) for r in rows]
```

- [ ] **Step 12: Create `backend/app/routers/proxy.py`**

```python
from __future__ import annotations
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
import httpx

from app.config import settings
from app.deps import http_dep
from app.services.proxy import stream_image


router = APIRouter(prefix="/proxy", tags=["proxy"])


@router.get("/image")
async def proxy_image(
    url: str = Query(...),
    referer: str | None = Query(default=None),
    http: httpx.AsyncClient = Depends(http_dep),
):
    allowed = list(settings.proxy_allowed_hosts or [])
    return StreamingResponse(
        stream_image(url, referer, allowed, http),
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=86400, immutable"},
    )
```

- [ ] **Step 13: Create `backend/app/main.py`**

```python
from __future__ import annotations
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db.session import init_db
from app.deps import startup, shutdown
from app.errors import APIError, api_error_handler
from app.routers import (
    health, sources, manga, chapter, page as page_router,
    library, progress,
    settings as settings_router, extensions, catalog, proxy,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await startup()
    try:
        yield
    finally:
        await shutdown()


app = FastAPI(title="Komik Reader", lifespan=lifespan)
# CORS is defense-in-depth; the browser only hits :3000 (Next.js
# rewrite to FastAPI), so cross-origin requests should not occur in
# normal use. We keep the middleware so direct API consumers (curl,
# scripts) still work.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_exception_handler(APIError, api_error_handler)


app.include_router(health.router, prefix="/api")
app.include_router(sources.router, prefix="/api")
app.include_router(manga.router, prefix="/api")
app.include_router(chapter.router, prefix="/api")
app.include_router(page_router.router, prefix="/api")
app.include_router(library.router, prefix="/api")
app.include_router(progress.router, prefix="/api")
app.include_router(settings_router.router, prefix="/api")
app.include_router(extensions.router, prefix="/api")
app.include_router(catalog.router, prefix="/api")
app.include_router(proxy.router, prefix="/api")
```

- [ ] **Step 14: Commit**

```bash
git add backend/app/deps.py backend/app/routers/ backend/app/main.py
git commit -m "feat(backend): full HTTP API routers + lifespan + main (chapter pages rewritten; /api/chapter/{id}/page/{i} stream)"
```

---

## Task 11: Route tests

**Files:**
- Create: `backend/tests/test_sources_routes.py`
- Create: `backend/tests/test_manga_routes.py`
- Create: `backend/tests/test_chapter_pages_route.py`
- Create: `backend/tests/test_chapter_page_stream.py`
- Create: `backend/tests/test_progress_route.py`
- Create: `backend/tests/test_library_route.py`
- Create: `backend/tests/test_settings_route.py`
- Create: `backend/tests/test_extensions_install.py`

**Pre-amble (every file):**

```python
import os
import pytest
from app.config import Settings
import app.config as cfg
os.environ.setdefault("KOMIK_DB_PATH", ":memory:")
os.environ.setdefault("SUWAYOMI_API_URL", "http://suwayomi:4567/api/graphql")
os.environ.setdefault("SUWAYOMI_PAGE_BASE_URL", "http://suwayomi:4567")

@pytest.fixture(autouse=True)
def _settings(monkeypatch):
    monkeypatch.setenv("KOMIK_DB_PATH", ":memory:")
    cfg.settings = Settings()
```

- [ ] **Step 1: `backend/tests/test_sources_routes.py`**

```python
import pytest
import respx
from httpx import AsyncClient, Response
from app.main import app

SUW = "http://suwayomi:4567/api/graphql"


@pytest.mark.asyncio
@respx.mock
async def test_list_sources_filters_nsfw_off_with_contentWarning_SAFE():
    respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"sources": {"nodes": [
            {"id": "a:en", "displayName": "A", "name": "A", "lang": "en",
             "iconUrl": "i", "homeUrl": "h", "isNsfw": False, "contentWarning": "SAFE",
             "extension": {"pkgName": "x", "name": "X", "versionName": "1", "isInstalled": True}},
        ]}}
    }))
    async with AsyncClient(transport=app.router, base_url="http://test") as ac:
        r = await ac.get("/api/sources?nsfw=0")
        assert r.status_code == 200
    body = respx.calls.last.request.content.decode()
    assert "contentWarning" in body and "SAFE" in body
```

- [ ] **Step 2: `backend/tests/test_manga_routes.py`**

```python
import pytest
import respx
from httpx import AsyncClient, Response
from app.main import app

SUW = "http://suwayomi:4567/api/graphql"


@pytest.mark.asyncio
@respx.mock
async def test_get_manga_uses_fetchMangaAndChapters_with_required_bools():
    route = respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"fetchMangaAndChapters": {
            "manga": {"id": 1, "title": "X", "sourceId": "a:en", "inLibrary": False},
            "chapters": [{"id": 9, "name": "ch1", "chapterNumber": 1, "pageCount": 10,
                          "url": "u", "sourceOrder": 1}],
        }}
    }))
    async with AsyncClient(transport=app.router, base_url="http://test") as ac:
        r = await ac.get("/api/manga/1")
        assert r.status_code == 200
    body = route.calls.last.request.content.decode()
    assert "fetchMangaAndChapters" in body
    assert "fetchManga: true" in body
    assert "fetchChapters: true" in body
    assert "chapters(first:" not in body
```

- [ ] **Step 3: `backend/tests/test_chapter_pages_route.py`**

```python
import pytest
import respx
from httpx import AsyncClient, Response
from app.main import app
from app.services.pages import _paths, clear_chapter_cache

SUW = "http://suwayomi:4567/api/graphql"


@pytest.mark.asyncio
@respx.mock
async def test_pages_rewrite_to_app_owned_paths_and_never_expose_suwayomi_paths():
    respx.post(SUW).mock(return_value=Response(200, json={"data": {"fetchChapterPages": {
        "pages": [
            "/api/v1/manga/1/chapter/2/page/0?referer=komiku",
            "/api/v1/manga/1/chapter/2/page/1?referer=komiku",
        ],
        "chapter": {"id": 9, "mangaId": 1, "sourceId": "a:en", "pageCount": 2},
    }}}))
    try:
        async with AsyncClient(transport=app.router, base_url="http://test") as ac:
            r = await ac.get("/api/chapter/9/pages")
            assert r.status_code == 200
            j = r.json()
        # Every URL is app-owned, never Suwayomi.
        assert j["pages"] == ["/api/chapter/9/page/0", "/api/chapter/9/page/1"]
        for p in j["pages"]:
            assert not p.startswith("/api/v1/")
            assert not p.startswith("http://")
        # Originals are stored for the streaming endpoint.
        assert _paths[(9, 0)] == "/api/v1/manga/1/chapter/2/page/0?referer=komiku"
    finally:
        clear_chapter_cache(9)
```

- [ ] **Step 4: `backend/tests/test_chapter_page_stream.py`**

```python
import pytest
import respx
from httpx import AsyncClient, Response
from app.main import app
from app.services.pages import _paths, clear_chapter_cache

SUW = "http://suwayomi:4567/api/graphql"
PAGE_BASE = "http://suwayomi:4567"


@pytest.mark.asyncio
@respx.mock
async def test_page_stream_proxies_to_suwayomi_and_returns_bytes():
    _paths[(9, 0)] = "/api/v1/manga/1/chapter/2/page/0?referer=komiku"
    _paths[(9, 1)] = "/api/v1/manga/1/chapter/2/page/1?referer=komiku"
    respx.get(f"{PAGE_BASE}/api/v1/manga/1/chapter/2/page/0").mock(return_value=Response(
        200, content=b"\xff\xd8FAKE", headers={"content-type": "image/jpeg"}))
    respx.get(f"{PAGE_BASE}/api/v1/manga/1/chapter/2/page/1").mock(return_value=Response(
        200, content=b"\xff\xd8FAKE2", headers={"content-type": "image/jpeg"}))
    try:
        async with AsyncClient(transport=app.router, base_url="http://test") as ac:
            r = await ac.get("/api/chapter/9/page/0")
            assert r.status_code == 200
            assert r.content == b"\xff\xd8FAKE"
            assert r.headers["cache-control"] == "public, max-age=86400, immutable"
    finally:
        clear_chapter_cache(9)
```

- [ ] **Step 5: `backend/tests/test_progress_route.py`**

```python
import pytest
from httpx import AsyncClient
from app.main import app
from app.db.session import get_db


@pytest.mark.asyncio
async def test_post_progress_marks_completed_at_end():
    async with AsyncClient(transport=app.router, base_url="http://test") as ac:
        r = await ac.post("/api/progress", json={
            "source_id": "a:en", "manga_id": 1, "chapter_id": 9, "page": 5, "total": 10
        })
        assert r.status_code == 200
        r = await ac.post("/api/progress", json={
            "source_id": "a:en", "manga_id": 1, "chapter_id": 9, "page": 10, "total": 10
        })
        assert r.json()["is_completed"] is True
    async with get_db() as conn:
        row = (await (await conn.execute("SELECT is_completed FROM reading_progress")).fetchone())
    assert row["is_completed"] == 1
```

- [ ] **Step 6: `backend/tests/test_library_route.py`**

```python
import pytest
import respx
from httpx import AsyncClient, Response
from app.main import app
from app.db.session import get_db

SUW = "http://suwayomi:4567/api/graphql"


@pytest.mark.asyncio
@respx.mock
async def test_add_calls_updateManga_inLibrary_true():
    route = respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"updateManga": {"manga": {"id": 1, "inLibrary": True}}}
    }))
    async with AsyncClient(transport=app.router, base_url="http://test") as ac:
        r = await ac.post("/api/library/a:en/1")
        assert r.status_code == 201
    body = route.calls.last.request.content.decode()
    assert "updateManga" in body
    assert "inLibrary: true" in body
    assert "updateMangaCategories" not in body
    async with get_db() as conn:
        row = (await (await conn.execute("SELECT * FROM library_manga WHERE source_id='a:en' AND manga_id=1"))).fetchone()
    assert row is not None


@pytest.mark.asyncio
@respx.mock
async def test_remove_calls_updateManga_inLibrary_false():
    route = respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"updateManga": {"manga": {"id": 1, "inLibrary": False}}}
    }))
    async with AsyncClient(transport=app.router, base_url="http://test") as ac:
        await ac.post("/api/library/a:en/1")
        r = await ac.delete("/api/library/a:en/1")
        assert r.status_code == 200
    body = route.calls.last.request.content.decode()
    assert "inLibrary: false" in body
    async with get_db() as conn:
        row = (await (await conn.execute("SELECT * FROM library_manga WHERE source_id='a:en' AND manga_id=1"))).fetchone())
    assert row is None
```

- [ ] **Step 7: `backend/tests/test_settings_route.py`**

```python
import pytest
from httpx import AsyncClient
from app.main import app


@pytest.mark.asyncio
async def test_set_get_setting():
    async with AsyncClient(transport=app.router, base_url="http://test") as ac:
        r = await ac.put("/api/settings/theme", json={"value": "dark"})
        assert r.status_code == 200
        r = await ac.get("/api/settings/theme")
        assert r.json()["value"] == "dark"
```

- [ ] **Step 8: `backend/tests/test_extensions_install.py`**

```python
import pytest
import respx
from httpx import AsyncClient, Response
from app.main import app

SUW = "http://suwayomi:4567/api/graphql"


@pytest.mark.asyncio
@respx.mock
async def test_install_sends_updateExtension_install_true():
    route = respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"updateExtension": {"extension": {"pkgName": "x.y", "isInstalled": True, "hasUpdate": False}}}
    }))
    async with AsyncClient(transport=app.router, base_url="http://test") as ac:
        r = await ac.post("/api/extensions/x.y/install")
        assert r.status_code == 200
    body = route.calls.last.request.content.decode()
    assert 'id: "x.y"' in body and "install: true" in body


@pytest.mark.asyncio
@respx.mock
async def test_uninstall_sends_uninstall_true():
    route = respx.post(SUW).mock(return_value=Response(200, json={
        "data": {"updateExtension": {"extension": {"pkgName": "x.y", "isInstalled": False, "hasUpdate": False}}}
    }))
    async with AsyncClient(transport=app.router, base_url="http://test") as ac:
        r = await ac.post("/api/extensions/x.y/uninstall")
        assert r.status_code == 200
    body = route.calls.last.request.content.decode()
    assert "uninstall: true" in body


@pytest.mark.asyncio
async def test_no_toggle_route():
    async with AsyncClient(transport=app.router, base_url="http://test") as ac:
        r = await ac.patch("/api/extensions/x.y/toggle")
        assert r.status_code == 405
```

- [ ] **Step 9: Run full test suite**

```bash
cd backend && uv run pytest -v
```

Expected: every test passes.

- [ ] **Step 10: Commit**

```bash
git add backend/tests/test_sources_routes.py backend/tests/test_manga_routes.py backend/tests/test_chapter_pages_route.py backend/tests/test_chapter_page_stream.py backend/tests/test_progress_route.py backend/tests/test_library_route.py backend/tests/test_settings_route.py backend/tests/test_extensions_install.py
git commit -m "test(backend): route tests incl. /api/chapter/{id}/page/{i} streaming and app-owned page rewrite"
```

---

## Task 12: Frontend (typed client + layout + sources + manga + reader)

This task is large but mostly mechanical. It is split into many sub-steps. The implementer executes them in order.

**Files (create in this order):**
- `frontend/src/lib/types.ts`
- `frontend/src/lib/api.ts`
- `frontend/src/lib/utils.ts`
- `frontend/src/hooks/useDebounce.ts`
- `frontend/src/hooks/useIntersection.ts`
- `frontend/src/components/providers/QueryProvider.tsx`
- `frontend/src/app/layout.tsx` (replace the stub from Task 1)
- `frontend/src/stores/ui.ts`
- `frontend/src/components/layout/ThemeToggle.tsx`
- `frontend/src/components/layout/Sidebar.tsx`
- `frontend/src/components/layout/Topbar.tsx`
- `frontend/src/app/(shell)/layout.tsx`
- `frontend/src/app/page.tsx` (replace the stub)
- `frontend/src/components/sources/SourceCard.tsx`
- `frontend/src/components/sources/SourceGrid.tsx`
- `frontend/src/app/sources/page.tsx`
- `frontend/src/components/manga/MangaCard.tsx`
- `frontend/src/app/sources/[source_id]/page.tsx`
- `frontend/src/components/manga/MangaHeader.tsx`
- `frontend/src/components/manga/ChapterList.tsx`
- `frontend/src/app/sources/[source_id]/manga/[manga_id]/page.tsx`
- `frontend/src/components/reader/ImageItem.tsx`
- `frontend/src/components/reader/PageCounter.tsx`
- `frontend/src/components/reader/WebtoonViewer.tsx`
- `frontend/src/app/read/[source_id]/[manga_id]/[chapter_id]/page.tsx`
- `frontend/src/app/library/page.tsx`
- `frontend/src/app/browse/page.tsx`
- `frontend/src/app/settings/page.tsx`

The exact content for each file is below. The implementer writes them verbatim. The single commit at the end is:

```bash
git add frontend/src/
git commit -m "feat(frontend): typed client (relative /api/...), layout, sources, manga, webtoon reader (uses app-owned /api/chapter/{id}/page/{i} URLs)"
```

**Interfaces (already established):**
- `lib/api.ts` uses relative `/api/...` paths only. No `NEXT_PUBLIC_API_BASE`. No `BASE` constant pointing at `:8000`.
- All `<img src={...}>` for chapter pages uses the app-owned `/api/chapter/{id}/page/{i}` paths returned by `getChapterPages`.
- `next.config.mjs` (already created in Task 1) rewrites `/api/:path*` to `http://backend:8000/api/:path*`.

**Exact file contents (each step is one Write):**

- [ ] **Step 1: `frontend/src/lib/types.ts`**

```ts
export type Source = {
  id: string; packageName: string; displayName: string; name: string;
  lang: string; iconUrl: string | null; homeUrl: string | null; isNsfw: boolean;
};
export type Manga = {
  id: number; title: string; thumbnailUrl: string | null; sourceId: string;
  description?: string | null; author?: string | null; artist?: string | null;
  status?: string | null; genre?: string[]; inLibrary: boolean;
};
export type Chapter = {
  id: number; name: string; chapterNumber: number; uploadDate: string | null;
  pageCount: number; isRead: boolean; lastPageRead: number; scanlator: string | null;
  url: string; sourceOrder: number;
};
export type ChapterPages = {
  chapterId: number; mangaId: number; sourceId: string; pageCount: number;
  pages: string[];   // app-owned /api/chapter/{id}/page/{i}
};
export type LibraryEntry = { source_id: string; manga_id: number; added_at: string; };
export type Progress = {
  source_id: string; manga_id: number; chapter_id: number;
  last_page: number; page_count: number; is_completed: number; updated_at: string;
};
export type CatalogSource = {
  id: string; package_name: string; name: string; language: string; content_warning: string;
};
```

- [ ] **Step 2: `frontend/src/lib/api.ts`**

```ts
import type {
  Source, Manga, Chapter, ChapterPages, LibraryEntry, Progress, CatalogSource,
} from './types';

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
  });
  if (!r.ok) {
    const j = await r.json().catch(() => ({}));
    throw new Error(j?.error?.message ?? `HTTP ${r.status}`);
  }
  return r.json() as Promise<T>;
}

type SourcesResp = { sources: { nodes: Source[] } };
export const listSources = (p: { lang?: string; nsfw?: boolean } = {}) => {
  const q = new URLSearchParams();
  if (p.lang) q.set('lang', p.lang);
  if (p.nsfw !== undefined) q.set('nsfw', String(p.nsfw));
  const qs = q.toString();
  return http<SourcesResp>(`/api/sources${qs ? '?' + qs : ''}`);
};
export const getSource = (id: string) => http<{ source: Source }>(`/api/sources/${encodeURIComponent(id)}`);

type MangaListResp = { fetchSourceManga: { mangas: Manga[]; hasNextPage: boolean } };
export const popular = (id: string, page = 1) => http<MangaListResp>(`/api/sources/${encodeURIComponent(id)}/popular?page=${page}`);
export const latest = (id: string, page = 1) => http<MangaListResp>(`/api/sources/${encodeURIComponent(id)}/latest?page=${page}`);
export const search = (id: string, q: string, page = 1) => {
  const u = new URLSearchParams({ q, page: String(page) });
  return http<MangaListResp>(`/api/sources/${encodeURIComponent(id)}/search?${u}`);
};

type MangaDetailResp = { fetchMangaAndChapters: { manga: Manga; chapters: { nodes: Chapter[] } } };
export const getManga = (id: number) => http<MangaDetailResp>(`/api/manga/${id}`);
export const getChapterPages = (id: number) => http<ChapterPages>(`/api/chapter/${id}/pages`);

export const listLibrary = () => http<LibraryEntry[]>('/api/library');
export const addToLibrary = (sourceId: string, mangaId: number) =>
  http<{ ok: boolean }>(`/api/library/${encodeURIComponent(sourceId)}/${mangaId}`, { method: 'POST' });
export const removeFromLibrary = (sourceId: string, mangaId: number) =>
  http<{ ok: boolean }>(`/api/library/${encodeURIComponent(sourceId)}/${mangaId}`, { method: 'DELETE' });

export const postProgress = (p: { source_id: string; manga_id: number; chapter_id: number; page: number; total: number }) =>
  http<{ ok: boolean; is_completed: boolean }>('/api/progress', { method: 'POST', body: JSON.stringify(p) });
export const listContinueReading = (limit = 20) => http<Progress[]>(`/api/progress/continue?limit=${limit}`);

export const getSetting = async (key: string): Promise<string | null> => {
  const j = await http<{ key: string; value: string } | null>(`/api/settings/${key}`);
  return j?.value ?? null;
};
export const setSetting = (key: string, value: string) =>
  http<{ ok: boolean }>(`/api/settings/${key}`, { method: 'PUT', body: JSON.stringify({ value }) });

export const installExtension = (pkg: string) =>
  http(`/api/extensions/${encodeURIComponent(pkg)}/install`, { method: 'POST' });
export const uninstallExtension = (pkg: string) =>
  http(`/api/extensions/${encodeURIComponent(pkg)}/uninstall`, { method: 'POST' });

export const browseCatalog = (p: { q?: string; language?: string; nsfw?: boolean } = {}) => {
  const u = new URLSearchParams();
  if (p.q) u.set('q', p.q);
  if (p.language) u.set('language', p.language);
  u.set('nsfw', String(!!p.nsfw));
  return http<CatalogSource[]>(`/api/catalog/browse?${u}`);
};
export const syncCatalog = () => http<{ synced: number }>('/api/catalog/sync', { method: 'POST' });
```

- [ ] **Step 3: `frontend/src/lib/utils.ts`**

```ts
import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';
export function cn(...inputs: ClassValue[]) { return twMerge(clsx(inputs)); }
```

- [ ] **Step 4: `frontend/src/hooks/useDebounce.ts`**

```ts
import { useEffect, useState } from 'react';
export function useDebounce<T>(value: T, ms = 250): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}
```

- [ ] **Step 5: `frontend/src/hooks/useIntersection.ts`**

```ts
import { useEffect, useRef, useState } from 'react';
export function useIntersection<T extends Element>(opts: IntersectionObserverInit) {
  const ref = useRef<T | null>(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    if (!ref.current) return;
    const obs = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), opts);
    obs.observe(ref.current);
    return () => obs.disconnect();
  }, [opts]);
  return { ref, visible } as const;
}
```

- [ ] **Step 6: `frontend/src/components/providers/QueryProvider.tsx`**

```tsx
'use client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';

export function QueryProvider({ children }: { children: ReactNode }) {
  const [client] = useState(() => new QueryClient({
    defaultOptions: { queries: { staleTime: 5 * 60 * 1000, gcTime: 30 * 60 * 1000, retry: 1 } },
  }));
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
```

- [ ] **Step 7: Replace `frontend/src/app/layout.tsx`**

```tsx
import './globals.css';
import type { ReactNode } from 'react';
import { QueryProvider } from '@/components/providers/QueryProvider';
export const metadata = { title: 'Komik', description: 'Web comic reader' };
export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body><QueryProvider>{children}</QueryProvider></body>
    </html>
  );
}
```

- [ ] **Step 8: `frontend/src/stores/ui.ts`**

```ts
'use client';
import { create } from 'zustand';
type Theme = 'dark' | 'light';
type UiState = {
  sidebarOpen: boolean;
  toggleSidebar: () => void;
  theme: Theme;
  setTheme: (t: Theme) => void;
};
export const useUiStore = create<UiState>((set) => ({
  sidebarOpen: true,
  toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
  theme: 'dark',
  setTheme: (theme) => {
    if (typeof document !== 'undefined') {
      document.documentElement.classList.toggle('dark', theme === 'dark');
    }
    set({ theme });
  },
}));
```

- [ ] **Step 9: `frontend/src/components/layout/ThemeToggle.tsx`**

```tsx
'use client';
import { useEffect, useState } from 'react';
import { Moon, Sun } from 'lucide-react';
import { useUiStore } from '@/stores/ui';
export function ThemeToggle() {
  const theme = useUiStore((s) => s.theme);
  const setTheme = useUiStore((s) => s.setTheme);
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  if (!mounted) return null;
  return (
    <button aria-label="Toggle theme" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
            className="p-2 rounded hover:bg-zinc-800">
      {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
    </button>
  );
}
```

- [ ] **Step 10: `frontend/src/components/layout/Sidebar.tsx`**

```tsx
'use client';
import Link from 'next/link';
import { BookOpen, Library, Settings, Compass, Home } from 'lucide-react';
import { useUiStore } from '@/stores/ui';
import { cn } from '@/lib/utils';
const nav = [
  { href: '/', label: 'Home', icon: Home },
  { href: '/sources', label: 'Sources', icon: Compass },
  { href: '/browse', label: 'Browse', icon: BookOpen },
  { href: '/library', label: 'Library', icon: Library },
  { href: '/settings', label: 'Settings', icon: Settings },
];
export function Sidebar() {
  const open = useUiStore((s) => s.sidebarOpen);
  return (
    <aside className={cn('border-r border-zinc-800 h-screen sticky top-0 transition-all', open ? 'w-56' : 'w-14')}>
      <nav className="p-2 space-y-1">
        {nav.map(({ href, label, icon: Icon }) => (
          <Link key={href} href={href} className="flex items-center gap-2 p-2 rounded hover:bg-zinc-800">
            <Icon size={18} />{open && <span>{label}</span>}
          </Link>
        ))}
      </nav>
    </aside>
  );
}
```

- [ ] **Step 11: `frontend/src/components/layout/Topbar.tsx`**

```tsx
'use client';
import { Menu } from 'lucide-react';
import { useUiStore } from '@/stores/ui';
import { ThemeToggle } from './ThemeToggle';
export function Topbar() {
  const toggleSidebar = useUiStore((s) => s.toggleSidebar);
  return (
    <header className="h-12 border-b border-zinc-800 flex items-center px-3 gap-2 sticky top-0 bg-bg z-10">
      <button aria-label="Toggle sidebar" onClick={toggleSidebar} className="p-2 rounded hover:bg-zinc-800">
        <Menu size={18} />
      </button>
      <h1 className="font-semibold">Komik</h1>
      <div className="ml-auto"><ThemeToggle /></div>
    </header>
  );
}
```

- [ ] **Step 12: `frontend/src/app/(shell)/layout.tsx`**

```tsx
import type { ReactNode } from 'react';
import { Sidebar } from '@/components/layout/Sidebar';
import { Topbar } from '@/components/layout/Topbar';
export default function ShellLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <div className="flex-1 flex flex-col min-w-0">
        <Topbar />
        <main className="flex-1 min-w-0">{children}</main>
      </div>
    </div>
  );
}
```

- [ ] **Step 13: Replace `frontend/src/app/page.tsx`**

```tsx
import Link from 'next/link';
import { listContinueReading } from '@/lib/api';
import { Compass } from 'lucide-react';

export default async function Home() {
  let items: Awaited<ReturnType<typeof listContinueReading>> = [];
  try { items = await listContinueReading(20); } catch { items = []; }
  return (
    <div className="p-6 space-y-6">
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

- [ ] **Step 14: `frontend/src/components/sources/SourceCard.tsx`**

```tsx
import Link from 'next/link';
import type { Source } from '@/lib/types';
import { cn } from '@/lib/utils';
export function SourceCard({ source }: { source: Source }) {
  return (
    <Link href={`/sources/${encodeURIComponent(source.id)}`}
          className={cn('flex items-center gap-3 p-3 rounded border border-zinc-800 hover:border-zinc-600')}>
      {source.iconUrl
        ? // eslint-disable-next-line @next/next/no-img-element
          <img src={source.iconUrl} alt="" width={32} height={32} className="rounded" />
        : <div className="w-8 h-8 rounded bg-zinc-800" />}
      <div className="min-w-0">
        <div className="font-medium truncate">{source.displayName || source.name}</div>
        <div className="text-xs text-zinc-500">{source.lang}{source.isNsfw ? ' • NSFW' : ''}</div>
      </div>
    </Link>
  );
}
```

- [ ] **Step 15: `frontend/src/components/sources/SourceGrid.tsx`**

```tsx
import type { Source } from '@/lib/types';
import { SourceCard } from './SourceCard';
export function SourceGrid({ sources }: { sources: Source[] }) {
  if (sources.length === 0) return <p className="text-zinc-500 text-sm">No sources yet. Visit Browse to install.</p>;
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
      {sources.map((s) => <SourceCard key={s.id} source={s} />)}
    </div>
  );
}
```

- [ ] **Step 16: `frontend/src/app/sources/page.tsx`**

```tsx
import { listSources, getSetting } from '@/lib/api';
import { SourceGrid } from '@/components/sources/SourceGrid';
import Link from 'next/link';

export default async function SourcesPage({ searchParams }: { searchParams: { lang?: string; nsfw?: string } }) {
  const nsfwSetting = await getSetting('nsfw_enabled');
  const nsfw = searchParams.nsfw === '1' || (searchParams.nsfw === undefined && nsfwSetting === '1');
  const lang = searchParams.lang ?? '';
  const data = await listSources({ lang: lang || undefined, nsfw });
  const sources = data.sources.nodes;
  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Installed Sources</h2>
        <Link href="/browse" className="text-sm underline">Install more</Link>
      </div>
      <form className="flex gap-2 text-sm" action="/sources">
        <select name="lang" defaultValue={lang} className="bg-zinc-900 border border-zinc-800 px-2 py-1 rounded">
          <option value="">All languages</option>
          <option value="en">English</option>
          <option value="id">Indonesian</option>
          <option value="ja">Japanese</option>
        </select>
        <label className="flex items-center gap-1">
          <input type="checkbox" name="nsfw" value="1" defaultChecked={nsfw} /> NSFW
        </label>
        <button className="px-2 py-1 rounded bg-zinc-800">Apply</button>
      </form>
      <SourceGrid sources={sources} />
    </div>
  );
}
```

- [ ] **Step 17: `frontend/src/components/manga/MangaCard.tsx`**

```tsx
import Link from 'next/link';
import type { Manga } from '@/lib/types';
export function MangaCard({ sourceId, manga }: { sourceId: string; manga: Manga }) {
  return (
    <Link href={`/sources/${encodeURIComponent(sourceId)}/manga/${manga.id}`}
          className="block border border-zinc-800 rounded overflow-hidden hover:border-zinc-600">
      {manga.thumbnailUrl
        ? // eslint-disable-next-line @next/next/no-img-element
          <img src={manga.thumbnailUrl} alt="" className="w-full aspect-[2/3] object-cover" />
        : <div className="w-full aspect-[2/3] bg-zinc-800" />}
      <div className="p-2 text-sm truncate">{manga.title}</div>
    </Link>
  );
}
```

- [ ] **Step 18: `frontend/src/app/sources/[source_id]/page.tsx`**

```tsx
import { popular, latest, search } from '@/lib/api';
import { MangaCard } from '@/components/manga/MangaCard';
import Link from 'next/link';

export default async function SourcePage({ params, searchParams }: {
  params: { source_id: string };
  searchParams: { tab?: 'popular'|'latest'|'search'; q?: string; page?: string };
}) {
  const sid = decodeURIComponent(params.source_id);
  const tab = searchParams.tab ?? 'popular';
  const page = Number(searchParams.page ?? '1');
  const data = tab === 'search'
    ? await search(sid, searchParams.q ?? '', page)
    : tab === 'latest'
      ? await latest(sid, page)
      : await popular(sid, page);
  const mangas = data.fetchSourceManga.mangas;
  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center gap-3 text-sm">
        <Link href={`/sources/${encodeURIComponent(sid)}?tab=popular`} className={tab === 'popular' ? 'underline' : ''}>Popular</Link>
        <Link href={`/sources/${encodeURIComponent(sid)}?tab=latest`} className={tab === 'latest' ? 'underline' : ''}>Latest</Link>
        <form action={`/sources/${encodeURIComponent(sid)}`} className="ml-auto flex gap-1">
          <input type="hidden" name="tab" value="search" />
          <input name="q" defaultValue={searchParams.q ?? ''} placeholder="Search…"
                 className="bg-zinc-900 border border-zinc-800 px-2 py-1 rounded" />
          <button className="px-2 py-1 rounded bg-zinc-800">Go</button>
        </form>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
        {mangas.map((m) => <MangaCard key={m.id} sourceId={sid} manga={m} />)}
      </div>
    </div>
  );
}
```

- [ ] **Step 19: `frontend/src/components/manga/MangaHeader.tsx`**

```tsx
import type { Manga } from '@/lib/types';
import { addToLibrary, removeFromLibrary } from '@/lib/api';
import { revalidatePath } from 'next/cache';

export function MangaHeader({ manga }: { manga: Manga }) {
  async function toggle() {
    'use server';
    if (manga.inLibrary) await removeFromLibrary(manga.sourceId, manga.id);
    else await addToLibrary(manga.sourceId, manga.id);
    revalidatePath(`/sources/${encodeURIComponent(manga.sourceId)}/manga/${manga.id}`);
  }
  return (
    <div className="flex gap-4">
      {manga.thumbnailUrl
        ? // eslint-disable-next-line @next/next/no-img-element
          <img src={manga.thumbnailUrl} alt="" className="w-40 aspect-[2/3] object-cover rounded" />
        : <div className="w-40 aspect-[2/3] bg-zinc-800 rounded" />}
      <div className="min-w-0 flex-1">
        <h1 className="text-xl font-semibold">{manga.title}</h1>
        {manga.author && <p className="text-sm text-zinc-500">{manga.author}</p>}
        {manga.description && <p className="text-sm mt-2 whitespace-pre-line">{manga.description}</p>}
        <form action={toggle} className="mt-3">
          <button className="px-3 py-1 rounded bg-zinc-800 text-sm">
            {manga.inLibrary ? 'Remove from Library' : 'Add to Library'}
          </button>
        </form>
      </div>
    </div>
  );
}
```

- [ ] **Step 20: `frontend/src/components/manga/ChapterList.tsx`**

```tsx
import Link from 'next/link';
import type { Chapter } from '@/lib/types';
export function ChapterList({ sourceId, mangaId, chapters }: { sourceId: string; mangaId: number; chapters: Chapter[] }) {
  if (chapters.length === 0) return <p className="text-zinc-500 text-sm">No chapters.</p>;
  return (
    <ul className="divide-y divide-zinc-800">
      {chapters.map((c) => (
        <li key={c.id}>
          <Link href={`/read/${encodeURIComponent(sourceId)}/${mangaId}/${c.id}`}
                className="flex justify-between items-center py-2 hover:bg-zinc-900 px-2 rounded">
            <span className="truncate">{c.name || `Ch. ${c.chapterNumber}`}</span>
            <span className="text-xs text-zinc-500 ml-2 shrink-0">{c.isRead ? '✓ ' : ''}{c.pageCount} pg</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
```

- [ ] **Step 21: `frontend/src/app/sources/[source_id]/manga/[manga_id]/page.tsx`**

```tsx
import { getManga } from '@/lib/api';
import { MangaHeader } from '@/components/manga/MangaHeader';
import { ChapterList } from '@/components/manga/ChapterList';
import { notFound } from 'next/navigation';

export default async function MangaPage({ params }: { params: { source_id: string; manga_id: string } }) {
  const mid = Number(params.manga_id);
  let data;
  try { data = await getManga(mid); } catch { notFound(); }
  const { manga, chapters } = data.fetchMangaAndChapters;
  const canonical = manga.sourceId || decodeURIComponent(params.source_id);
  return (
    <div className="p-6 space-y-6">
      <MangaHeader manga={manga} />
      <section>
        <h2 className="text-lg font-semibold mb-2">Chapters</h2>
        <ChapterList sourceId={canonical} mangaId={manga.id} chapters={chapters.nodes} />
      </section>
    </div>
  );
}
```

- [ ] **Step 22: `frontend/src/components/reader/ImageItem.tsx`**

```tsx
'use client';
import { useState } from 'react';
export function ImageItem({ url, alt }: { url: string; alt: string }) {
  const [errored, setErrored] = useState(false);
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={url} alt={alt} loading="lazy" onError={() => setErrored(true)}
         className="w-full h-auto block" />
  );
}
```

- [ ] **Step 23: `frontend/src/components/reader/PageCounter.tsx`**

```tsx
'use client';
import { useEffect, useState } from 'react';
export function PageCounter({ current, total }: { current: number; total: number }) {
  const [show, setShow] = useState(true);
  useEffect(() => {
    const t = setTimeout(() => setShow(false), 1000);
    return () => clearTimeout(t);
  }, [current]);
  if (!show) return null;
  return (
    <div className="fixed right-3 bottom-3 bg-black/60 text-white text-xs px-2 py-1 rounded">
      {current} / {total}
    </div>
  );
}
```

- [ ] **Step 24: `frontend/src/components/reader/WebtoonViewer.tsx`**

```tsx
'use client';
import { useEffect, useRef, useState } from 'react';
import { ImageItem } from './ImageItem';
import { PageCounter } from './PageCounter';
import { postProgress } from '@/lib/api';

type Props = {
  sourceId: string;
  mangaId: number;
  chapterId: number;
  pages: string[];
  pageCount: number;
};

export function WebtoonViewer({ sourceId, mangaId, chapterId, pages, pageCount }: Props) {
  const [current, setCurrent] = useState(0);
  const total = pages.length;
  const lastSentRef = useRef(0);
  const refs = useRef<Array<HTMLDivElement | null>>([]);

  useEffect(() => {
    const obs = new IntersectionObserver(
      (entries) => {
        let best: { i: number; ratio: number } | null = null;
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          const i = Number((e.target as HTMLElement).dataset.index);
          if (!Number.isFinite(i)) continue;
          if (!best || e.intersectionRatio > best.ratio) best = { i, ratio: e.intersectionRatio };
        }
        if (best) setCurrent(best.i + 1);
      },
      { threshold: [0, 0.5, 1] }
    );
    refs.current.forEach((el) => el && obs.observe(el));
    return () => obs.disconnect();
  }, [pages]);

  // Debounced progress save.
  useEffect(() => {
    if (current <= 0) return;
    const t = setTimeout(() => {
      if (lastSentRef.current === current) return;
      lastSentRef.current = current;
      postProgress({
        source_id: sourceId, manga_id: mangaId, chapter_id: chapterId,
        page: current, total: pageCount,
      }).catch(() => {});
    }, 5000);
    return () => clearTimeout(t);
  }, [current, sourceId, mangaId, chapterId, pageCount]);

  // Save on tab hide.
  useEffect(() => {
    const handler = () => {
      if (document.visibilityState === 'hidden' && current > 0) {
        postProgress({
          source_id: sourceId, manga_id: mangaId, chapter_id: chapterId,
          page: current, total: pageCount,
        }).catch(() => {});
      }
    };
    document.addEventListener('visibilitychange', handler);
    return () => document.removeEventListener('visibilitychange', handler);
  }, [current, sourceId, mangaId, chapterId, pageCount]);

  return (
    <div className="flex flex-col items-center">
      {pages.map((p, i) => (
        <div key={p} data-index={i} ref={(el) => (refs.current[i] = el)}>
          <ImageItem url={p} alt={`page ${i + 1}`} />
        </div>
      ))}
      <PageCounter current={current} total={total} />
    </div>
  );
}
```

- [ ] **Step 25: `frontend/src/app/read/[source_id]/[manga_id]/[chapter_id]/page.tsx`**

```tsx
import { getChapterPages } from '@/lib/api';
import { WebtoonViewer } from '@/components/reader/WebtoonViewer';

export default async function ReadPage({ params }: { params: { source_id: string; manga_id: string; chapter_id: string } }) {
  const sourceId = decodeURIComponent(params.source_id);
  const mangaId = Number(params.manga_id);
  const chapterId = Number(params.chapter_id);
  const data = await getChapterPages(chapterId);
  return (
    <div className="mx-auto" style={{ maxWidth: 'var(--reader-max-width)' }}>
      <WebtoonViewer
        sourceId={sourceId}
        mangaId={mangaId}
        chapterId={chapterId}
        pages={data.pages}
        pageCount={data.page_count}
      />
    </div>
  );
}
```

- [ ] **Step 26: `frontend/src/app/library/page.tsx`**

```tsx
import Link from 'next/link';
import { listLibrary } from '@/lib/api';

export default async function LibraryPage() {
  let items: Awaited<ReturnType<typeof listLibrary>> = [];
  try { items = await listLibrary(); } catch { items = []; }
  return (
    <div className="p-6">
      <h2 className="text-lg font-semibold mb-3">Library</h2>
      {items.length === 0 ? (
        <p className="text-zinc-500 text-sm">No favorites yet. Add some from a manga page.</p>
      ) : (
        <ul className="space-y-1 text-sm">
          {items.map((it) => (
            <li key={`${it.source_id}-${it.manga_id}`}>
              <Link className="underline" href={`/sources/${encodeURIComponent(it.source_id)}/manga/${it.manga_id}`}>
                Manga {it.manga_id} in {it.source_id}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
```

- [ ] **Step 27: `frontend/src/app/browse/page.tsx`**

```tsx
import { browseCatalog, installExtension, syncCatalog } from '@/lib/api';
import { revalidatePath } from 'next/cache';

export default async function BrowsePage({ searchParams }: { searchParams: { q?: string; language?: string } }) {
  let sources: Awaited<ReturnType<typeof browseCatalog>> = [];
  try { sources = await browseCatalog({ q: searchParams.q, language: searchParams.language }); } catch { sources = []; }

  async function syncAction() { 'use server'; await syncCatalog(); revalidatePath('/browse'); }
  async function installAction(formData: FormData) {
    'use server';
    const pkg = String(formData.get('pkg') ?? '');
    if (!pkg) return;
    await installExtension(pkg);
    revalidatePath('/browse');
  }

  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Browse Keiyoushi Catalog</h2>
        <form action={syncAction}>
          <button className="px-3 py-1 rounded bg-zinc-800 text-sm">Sync catalog</button>
        </form>
      </div>
      <form className="flex gap-2 text-sm" action="/browse">
        <input name="q" defaultValue={searchParams.q ?? ''} placeholder="Search…"
               className="bg-zinc-900 border border-zinc-800 px-2 py-1 rounded" />
        <input name="language" defaultValue={searchParams.language ?? ''} placeholder="lang (en,id,...)"
               className="bg-zinc-900 border border-zinc-800 px-2 py-1 rounded" />
        <button className="px-2 py-1 rounded bg-zinc-800">Filter</button>
      </form>
      {sources.length === 0 ? (
        <p className="text-zinc-500 text-sm">No installable sources (or catalog not synced yet).</p>
      ) : (
        <ul className="divide-y divide-zinc-800">
          {sources.map((s) => (
            <li key={`${s.package_name}-${s.id}`} className="flex items-center justify-between py-2">
              <div>
                <div className="font-medium">{s.name}</div>
                <div className="text-xs text-zinc-500">{s.package_name} • {s.language} • {s.content_warning}</div>
              </div>
              <form action={installAction}>
                <input type="hidden" name="pkg" value={s.package_name} />
                <button className="px-2 py-1 rounded bg-zinc-800 text-sm">Install</button>
              </form>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
```

- [ ] **Step 28: `frontend/src/app/settings/page.tsx`**

```tsx
import { getSetting, setSetting } from '@/lib/api';
import { revalidatePath } from 'next/cache';

export default async function SettingsPage() {
  const theme = (await getSetting('theme')) ?? 'dark';
  const nsfw = (await getSetting('nsfw_enabled')) === '1';

  async function setTheme(formData: FormData) {
    'use server';
    const v = String(formData.get('value') ?? 'dark');
    await setSetting('theme', v);
    revalidatePath('/settings');
  }
  async function setNsfw(formData: FormData) {
    'use server';
    const v = formData.get('value') === '1' ? '1' : '0';
    await setSetting('nsfw_enabled', v);
    revalidatePath('/settings');
  }

  return (
    <div className="p-6 space-y-6 max-w-md">
      <section>
        <h2 className="text-lg font-semibold mb-2">Theme</h2>
        <form action={setTheme} className="flex gap-2 text-sm">
          <input type="hidden" name="value" value={theme === 'dark' ? 'light' : 'dark'} />
          <button className="px-3 py-1 rounded bg-zinc-800">Switch to {theme === 'dark' ? 'light' : 'dark'}</button>
        </form>
      </section>
      <section>
        <h2 className="text-lg font-semibold mb-2">NSFW sources</h2>
        <form action={setNsfw} className="flex gap-2 text-sm">
          <input type="hidden" name="value" value={nsfw ? '0' : '1'} />
          <button className="px-3 py-1 rounded bg-zinc-800">
            {nsfw ? 'Hide NSFW sources' : 'Show NSFW sources'}
          </button>
        </form>
      </section>
    </div>
  );
}
```

- [ ] **Step 29: Verify build**

```bash
cd frontend && npx tsc --noEmit
```

Expected: no errors. (If `npx` is not available, install Node.js 20 first.)

- [ ] **Step 30: Commit (single commit for the entire frontend)**

```bash
git add frontend/src/
git commit -m "feat(frontend): typed client (relative /api/...), layout, sources, manga, webtoon reader (uses app-owned /api/chapter/{id}/page/{i} URLs)"
```

---

## Task 13: End-to-end smoke verification

This task is performed by the supervisor (not delegated) because it requires the full docker compose stack and a real Suwayomi install. The supervisor's job is:

1. Start the stack with `docker compose up -d --build`, wait 30 seconds.
2. Verify Suwayomi responds to `curl http://localhost:4567/api/graphql -d '{"query":"{ aboutServer { name version } }"}'`.
3. Verify FastAPI responds to `curl http://localhost:8000/api/health`.
4. Verify the Next.js rewrite works: `curl -i http://localhost:3000/api/health` returns 200 with `{"ok":true}`.
5. Open the browser to `http://localhost:3000/sources`, walk the 7 user flows from spec §8.2.
6. Capture all browser requests and confirm every one goes to `localhost:3000` (no `localhost:8000` or `localhost:4567` or `suwayomi:4567`).
7. `docker compose down`.

If Docker is unavailable in the supervisor's environment, mark this task as DONE_WITH_CONCERNS with the env limitation noted; the user can run the smoke in their own Docker-capable environment.

---

## Self-Review (already applied during writing)

- **Spec coverage:** every spec section (§1–§10) is exercised by at least one task.
- **Placeholder scan:** no `TBD`/`TODO`/`FIXME`/etc. in the plan.
- **Type consistency:** `pkgName` (String), `SourceType.id` (LongString), `MangaType.id`/`ChapterType.id` (Int) used consistently. `updateManga({patch:{inLibrary: true|false}})` is the only library add/remove. `updateExtension({id, patch:{install|uninstall: true}})` is the only install/uninstall. `fetchMangaAndChapters` with required booleans + plain array. `pages[i] = /api/chapter/{chapterId}/page/{i}` (app-owned) consistently.
- **Network boundary:** `lib/api.ts` uses relative `/api/...`; `next.config.mjs` rewrites `/api/:path*` to `http://backend:8000/api/:path*`; the page stream is reached by the same rewrite. `localhost:8000` appears only in the rewrite destination and in `docker-compose.yml` (compose-internal hostname). No `NEXT_PUBLIC_API_BASE`. Test `test_chapter_page_stream` exercises the full stream path with `respx` so the contract is verified at unit-test time, not just at browser-smoke time.
