# DESIGN: Comic Reader Web Application (Keiyoushi Integration)

Dokumen desain arsitektur, spesifikasi teknis, skema database, API contract, dan desain antarmuka untuk Web-based Comic Reader.

---

## 1. System Architecture Overview

```
+-----------------------------------------------------------------------+
|                             Client Browser                            |
|  (Next.js 14 PWA / Responsive UI: Webtoon, Single Page, Double Page)  |
+-----------------------------------+-----------------------------------+
                                    | (REST API / JSON / Image Stream)
                                    v
+-----------------------------------------------------------------------+
|                         FastAPI Backend (:8000)                       |
|                                                                       |
|  +--------------------+  +--------------------+  +-----------------+  |
|  | Catalog & Search   |  | Chapter & Reader   |  | Image Proxy &   |  |
|  | Controller         |  | Controller         |  | Anti-Hotlink    |  |
|  +---------+----------+  +---------+----------+  +--------+--------+  |
|            |                       |                      |           |
|  +---------v-----------------------v----------------------v--------+  |
|  |                     Services & Bridge Layer                     |  |
|  |  - Keiyoushi Catalog Ingestion Service (Cron/TTL Sync)          |  |
|  |  - Source Parser / Scraper Engine (HTML/API Adapter)            |  |
|  |  - Stream Proxy with Header spoofing (Referer/User-Agent)       |  |
|  +---------------------------------+-------------------------------+  |
|                                    |                                  |
+------------------------------------+----------------------------------+
                                     |
               +---------------------+---------------------+
               |                                           |
               v                                           v
+-----------------------------+             +-----------------------------+
|    SQLite Database (WAL)    |             |       External Sources      |
|  - Extension Catalog Cache  |             |  - GitHub Keiyoushi Repo    |
|  - Manga Metadata & History |             |  - Comic Host CDNs / APIs   |
|  - Reading Bookmarks        |             +-----------------------------+
+-----------------------------+
```

---

## 2. Extension & Content Ingestion Strategy

Keiyoushi mendistribusikan APK biner untuk Android (Tachiyomi/Mihon). Untuk platform web, sistem menggunakan arsitektur **Hybrid Ingestion & Source Adapters**:

1. **Catalog Ingestion**: Backend mengambil `index.json` dari `https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.json` setiap 24 jam sekali (atau manual sync), memfilter bahasa (`id`, `en`, `all`), dan menyimpannya di SQLite.
2. **Source Engine (Scraper / Direct API Bridge)**:
   - Sumber berbasis REST API (e.g., MangaDex) dipanggil langsung via backend adapter.
   - Sumber berbasis web HTML di-scrape menggunakan Python `httpx` + `selectolax` (fast HTML parser) / `BeautifulSoup` dengan header browser lengkap.
3. **Image Proxy & Referer Bypassing**:
   - Banyak hosting komik memblokir hotlinking (CORS / 403 Forbidden tanpa header `Referer`).
   - Endpoint `/api/proxy/image?url=<encoded_url>&referer=<encoded_referer>` bertindak sebagai streaming reverse-proxy agar gambar selalu tampil mulus di browser.

---

## 3. Database Architecture (SQLite)

Database disimpan di file lokal `/home/swanster/projects/komik/data/komik.db`. Mode SQLite diatur ke **WAL (Write-Ahead Logging)** untuk konkurensi optimal.

### 3.1 Entity Relationship Model

```
+-------------------+       +--------------------+       +--------------------+
|    extensions     | 1   * |      mangas        | 1   * |      chapters      |
|-------------------|-------|--------------------|-------|--------------------|
| id (PK)           |       | id (PK)            |       | id (PK)            |
| pkg_name (UQ)     |       | extension_id (FK)  |       | manga_id (FK)      |
| name              |       | source_manga_id    |       | source_chapter_id  |
| lang              |       | title              |       | chapter_number     |
| base_url          |       | cover_url          |       | title              |
| nsfw              |       | author             |       | chapter_url        |
| version           |       | description        |       | release_date       |
| is_enabled        |       | genres (JSON)      |       | created_at         |
+-------------------+       | status             |       +---------+----------+
                            | updated_at         |                 | 1
                            +---------+----------+                 |
                                      | 1                          | *
                                      | *                +---------v----------+
                            +---------v----------+       |  reading_history   |
                            |     favorites      |       |--------------------|
                            |--------------------|       | id (PK)            |
                            | id (PK)            |       | manga_id (FK)      |
                            | manga_id (FK)      |       | chapter_id (FK)    |
                            | created_at         |       | last_page_read     |
                            +--------------------+       | total_pages        |
                                                         | is_completed       |
                                                         | updated_at         |
                                                         +--------------------+
```

### 3.2 DDL Schema

```sql
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- 1. Extensions Catalog
CREATE TABLE IF NOT EXISTS extensions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pkg_name TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    lang TEXT NOT NULL DEFAULT 'en',
    version TEXT NOT NULL,
    nsfw INTEGER NOT NULL DEFAULT 0,
    base_url TEXT NOT NULL,
    icon_url TEXT,
    is_enabled INTEGER NOT NULL DEFAULT 1,
    raw_source_json TEXT,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 2. Manga Metadata Cache
CREATE TABLE IF NOT EXISTS mangas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    extension_id INTEGER NOT NULL,
    source_manga_id TEXT NOT NULL,
    title TEXT NOT NULL,
    slug TEXT NOT NULL,
    cover_url TEXT,
    author TEXT,
    artist TEXT,
    description TEXT,
    genres TEXT, -- JSON Array: ["Action", "Fantasy"]
    status TEXT DEFAULT 'ONGOING', -- ONGOING, COMPLETED, HIATUS
    source_url TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (extension_id) REFERENCES extensions(id) ON DELETE CASCADE,
    UNIQUE(extension_id, source_manga_id)
);

-- 3. Chapters
CREATE TABLE IF NOT EXISTS chapters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    manga_id INTEGER NOT NULL,
    source_chapter_id TEXT NOT NULL,
    chapter_number REAL NOT NULL,
    title TEXT,
    chapter_url TEXT NOT NULL,
    release_date TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (manga_id) REFERENCES mangas(id) ON DELETE CASCADE,
    UNIQUE(manga_id, source_chapter_id)
);

-- 4. Favorites / Library
CREATE TABLE IF NOT EXISTS favorites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    manga_id INTEGER UNIQUE NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (manga_id) REFERENCES mangas(id) ON DELETE CASCADE
);

-- 5. Reading History & Progress
CREATE TABLE IF NOT EXISTS reading_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    manga_id INTEGER NOT NULL,
    chapter_id INTEGER NOT NULL,
    last_page_read INTEGER NOT NULL DEFAULT 1,
    total_pages INTEGER NOT NULL DEFAULT 1,
    is_completed INTEGER NOT NULL DEFAULT 0,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (manga_id) REFERENCES mangas(id) ON DELETE CASCADE,
    FOREIGN KEY (chapter_id) REFERENCES chapters(id) ON DELETE CASCADE,
    UNIQUE(manga_id)
);

-- 6. User Settings
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for Fast Querying
CREATE INDEX IF NOT EXISTS idx_extensions_lang_nsfw ON extensions(lang, nsfw, is_enabled);
CREATE INDEX IF NOT EXISTS idx_mangas_title ON mangas(title);
CREATE INDEX IF NOT EXISTS idx_chapters_manga_num ON chapters(manga_id, chapter_number DESC);
CREATE INDEX IF NOT EXISTS idx_history_updated ON reading_history(updated_at DESC);
```

---

## 4. API Specification (FastAPI)

Base URL: `http://localhost:8000/api`

### 4.1 Extension & Source Management
- `GET /api/extensions`
  - **Query**: `lang=id,en`, `nsfw=false`, `search=asura`
  - **Response**: List ekstensi yang tersedia, status instalasi/enable.
- `POST /api/extensions/sync`
  - Sinkronisasi ulang katalog ekstensi dari GitHub Keiyoushi.
- `PATCH /api/extensions/:pkg_name/toggle`
  - Enable/disable sumber ekstensi tertentu.

### 4.2 Manga Catalog & Search
- `GET /api/sources/:pkg_name/popular?page=1`
  - Mengambil daftar komik populer/terbaru dari sumber tertentu.
- `GET /api/sources/:pkg_name/search?q=solo&page=1`
  - Pencarian komik di spesifik sumber.
- `GET /api/mangas/:id`
  - Detail komik, sinopsis, genre, dan list seluruh chapter.

### 4.3 Chapter & Reader
- `GET /api/chapters/:id/pages`
  - Mengambil daftar URL halaman gambar untuk chapter yang dipilih.
  - **Response**: `{"chapter_id": 12, "pages": ["https://cdn.../1.jpg", "https://cdn.../2.jpg"], "referer": "https://source.com"}`
- `POST /api/history`
  - Simpan progres membaca: `{"manga_id": 1, "chapter_id": 12, "page": 15, "total": 24}`

### 4.4 Image Proxy (Bypass Anti-Hotlink & CORS)
- `GET /api/proxy/image`
  - **Query**: `url=<image_url>`, `referer=<referer_url>`
  - **Behavior**: Stream gambar langsung dengan browser headers. Menghindari CORS & 403 Forbidden.

---

## 5. Frontend Architecture & UI/UX (Next.js 14)

### 5.1 Technology Stack
- **Framework**: Next.js 14 (App Router)
- **UI & Components**: Tailwind CSS + shadcn/ui + Lucide Icons
- **Data Fetching**: TanStack React Query v5 (caching & optimistic updates)
- **Virtual Scrolling**: `@tanstack/react-virtual` untuk pembacaan Webtoon vertikal ribuan pixel tanpa lag.

### 5.2 Page & Route Structure
```
app/
├── layout.tsx                # Root layout (Sidebar, ThemeProvider, QueryClient)
├── page.tsx                  # Home: Recent History, Library, Popular Manga
├── library/
│   └── page.tsx              # Bookmark / Favorit komik
├── sources/
│   ├── page.tsx              # Browse available Keiyoushi Extensions (Filter by Lang, NSFW)
│   └── [pkg]/
│       └── page.tsx          # Source Explorer (Popular, Latest, Search in source)
├── manga/
│   └── [id]/
│       └── page.tsx          # Manga Detail (Cover, Info, Chapter List, Resume Read)
├── read/
│   └── [chapterId]/
│       └── page.tsx          # Reader Page (Webtoon Scroll / Paged Reader Mode)
└── settings/
    └── page.tsx              # Reader preference (layout, proxy settings, nsfw toggle)
```

### 5.3 Reader Modes & Responsive Design
1. **Vertical / Webtoon Mode (Default untuk Manhwa/Webtoon)**:
   - Infinite vertical scroll.
   - Lazy load images dengan placeholder skeleton.
   - Indikator nomor halaman floating.
2. **Single / Double Page Mode (Default untuk Manga Jepang)**:
   - Right-to-Left (RTL) / Left-to-Right (LTR) flip.
   - Keyboard navigation (Arrow keys, Space).
   - Fit-to-screen (Height/Width).
3. **Viewport Adaptation**:
   - Default: Desktop Landscape (1920x1080) dengan sidebar navigasi chapter collapsible.
   - Mobile/Vertical (1080x1920): Fullscreen reader dengan touch swipe dan tap-to-toggle header/footer.

---

## 6. Directory Structure

```
/home/swanster/projects/komik/
├── prd.md                    # Product Requirement Document
├── DESIGN.md                 # Technical Architecture & Design Spec (Dokumen ini)
├── data/
│   └── komik.db              # SQLite Database file
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py           # FastAPI entrypoint & CORS config
│   │   ├── config.py         # Settings & environment variables
│   │   ├── db/
│   │   │   ├── session.py    # aiosqlite connection pool & WAL init
│   │   │   └── schema.sql    # DDL Migration script
│   │   ├── models/           # Pydantic schemas (Request/Response)
│   │   ├── services/
│   │   │   ├── catalog.py    # Keiyoushi index.json fetcher & cache
│   │   │   ├── scraper.py    # Multi-source scraper adapters
│   │   │   └── proxy.py      # Image stream proxy & referer spoofing
│   │   └── routers/
│   │       ├── extensions.py
│   │       ├── mangas.py
│   │       ├── chapters.py
│   │       └── proxy.py
│   ├── requirements.txt
│   └── run.sh
└── frontend/
    ├── package.json
    ├── tailwind.config.js
    ├── next.config.mjs
    ├── src/
    │   ├── app/              # Next.js App Router pages
    │   ├── components/
    │   │   ├── ui/           # shadcn components (Button, Dialog, etc.)
    │   │   ├── reader/       # WebtoonViewer, PagedViewer, ReaderControls
    │   │   ├── manga/        # MangaCard, ChapterList, MangaHeader
    │   │   └── layout/       # Sidebar, Navbar, MobileNav
    │   ├── lib/              # API client, utils, constants
    │   └── hooks/            # useReader, useHistory, useBookmarks
    └── public/
```

---

## 7. Security, Resilience & Performance

1. **Anti-Bot & Rate-Limiting Mitigation**:
   - Backend menggunakan persistent `httpx.AsyncClient` dengan pool koneksi dan random browser user-agents.
   - Cache metadata manga dan chapter list di SQLite selama 6 jam untuk mencegah beban berlebih ke web target.
2. **Content Protection & NSFW Safety**:
   - Sumber berlabel `nsfw: 1` disembunyikan secara default.
   - Harus diaktifkan via switch eksplisit di halaman Settings.
3. **Bandwidth Optimization**:
   - Image Proxy menyalurkan stream chunk (`Transfer-Encoding: chunked`) tanpa buffering seluruh isi file ke memori backend.

---

## 8. Verification & Next Steps

1. **Step 1**: Inisialisasi struktur folder `/home/swanster/projects/komik/backend` dan `/home/swanster/projects/komik/frontend`.
2. **Step 2**: Setup SQLite schema dan tes parser sinkronisasi `index.json` dari Keiyoushi repo.
3. **Step 3**: Buat FastAPI bridge & image proxy endpoint, uji coba parsing 1-2 source populer (misal: MangaDex / Asura / Komiku).
4. **Step 4**: Setup frontend Next.js 14 + Reader UI.
