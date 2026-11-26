# Review Fixes Implementation Plan (Must Fix -> Should Fix)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix all Must Fix bugs and Should Fix quality/test/lean issues identified in the uncommitted changes across the Komik backend and frontend.

**Architecture:** Fixes are ordered strictly by priority: Must Fix first (frontend Sources filter, stale route error state on Manga/Read pages, SQLite session expiry comparison), followed by Should Fix (Browse/Settings error handling, missing backend tests for `config.py` and `auth.py`, dead code deletion and auth/register deduplication). Each task ends in an independently verifiable passing build or test run.

**Tech Stack:** FastAPI, aiosqlite, bcrypt, Pydantic v2, pytest, Next.js 14 App Router (`'use client'`), TypeScript.

**Spec:** N/A (addresses findings 1–7 from the `/ponytail-review` of the current working tree).

## Global Constraints

- Browser only communicates with same-origin `/api/...` (via `next.config.mjs` rewrite); never call FastAPI `:8000` or Suwayomi `:4567` directly from client code.
- Preserve `export const runtime = 'edge';` in `frontend/src/app/layout.tsx` and `frontend/src/app/(shell)/layout.tsx` for Cloudflare Pages compatibility.
- Backend API error responses must use `APIError(code, message, status_code)` (`{"error": {"code": ..., "message": ...}}`).
- All backend tests run via `backend/.venv/bin/pytest -v`; frontend checks run via `npx tsc --noEmit` and `npm run build` in `frontend/`.

## Review Focus

- Unchecking NSFW on `/sources` when `nsfw_enabled` setting is `'1'` must actually hide NSFW sources and keep the checkbox unchecked.
- Navigating from a failed `/sources/{sid}/manga/{mid}` or `/read/...` route to a valid route must clear the previous error state and display the new data.
- A session row whose `expires_at` is earlier on the same UTC calendar day must be rejected by `get_current_user` and `/api/auth/me` and purged on login.
- Passwords longer than 72 UTF-8 bytes must register and log in without raising `ValueError` from `bcrypt>=5.0`.
- `PROXY_ALLOWED_HOSTS` and `CORS_ORIGINS` must parse comma-separated strings, JSON arrays, and empty strings cleanly from `.env`.

---

### Task 1: [Must Fix #1] Perbaiki filter bahasa & NSFW pada halaman Sources

**Files:**
- Modify: `frontend/src/app/(shell)/sources/page.tsx:1-40`

**Interfaces:**
- Consumes: `listSources`, `getSetting` from `@/lib/api.client`; `useRouter` from `next/navigation`
- Produces: `SourcesPage({ searchParams }: { searchParams: { lang?: string; nsfw?: string } })`

- [ ] **Step 1: Ubah state dan sinkronisasi URL pada `frontend/src/app/(shell)/sources/page.tsx`**

Ganti `useEffect(..., [])`, form uncontrolled (`defaultValue=""`, `defaultChecked`), dan fetch tanpa `try/catch` menjadi:
1. State `lang` (inisialisasi `searchParams.lang ?? ''`), `nsfw` (`boolean`), `error` (`string`), dan `router = useRouter()`.
2. Di `useEffect(..., [searchParams.lang, searchParams.nsfw])`:
   - Gunakan flag `cancelled` untuk mencegah stale update.
   - Dalam `try/catch`: jika `searchParams.nsfw` adalah `'1'` atau `'0'`, gunakan nilai tersebut (`searchParams.nsfw === '1'`); jika `undefined`, ambil `await getSetting('nsfw_enabled') === '1'`.
   - Sinkronkan `setLang(nextLang)` dan `setNsfw(resolvedNsfw)`, lalu panggil `listSources({ lang: nextLang || undefined, nsfw: resolvedNsfw })` dan `setSources(data.sources.nodes)`.
   - Pada `catch`: set `error` dan kosongkan `sources`.
3. Pada `<form>` ubah ke `onSubmit`: bangun `URLSearchParams` dengan `lang` (jika non-empty) dan selalu sertakan `nsfw` (`'1'` atau `'0'`) lalu panggil `router.push('/sources?' + params.toString())`.
4. Ubah `<select>` menjadi controlled (`value={lang}`, `onChange={(e) => setLang(e.target.value)}`) dan `<input type="checkbox">` menjadi controlled (`checked={nsfw}`, `onChange={(e) => setNsfw(e.target.checked)}`). Render pesan `error` jika non-empty.

- [ ] **Step 2: Verifikasi TypeScript dan production build**

Run: `cd frontend && npx tsc --noEmit && npm run build`
Expected: Exit code 0 tanpa error TypeScript atau build error.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/app/\(shell\)/sources/page.tsx
git commit -m "fix(frontend): sync sources language and nsfw filter state with URL and settings"
```

---

### Task 2: [Must Fix #2] Reset error & stale state saat route param berubah di MangaPage dan ReadPage

**Files:**
- Modify: `frontend/src/app/(shell)/sources/[source_id]/manga/[manga_id]/page.tsx:7-23`
- Modify: `frontend/src/app/(shell)/read/[source_id]/[manga_id]/[chapter_id]/page.tsx:7-29`

**Interfaces:**
- Consumes: `getManga`, `getChapterPages` from `@/lib/api.client`
- Produces: Reset state bersih setiap kali `params.manga_id` atau `params.chapter_id` berubah

- [ ] **Step 1: Reset `missing` dan `data` di `MangaPage`**

Di `frontend/src/app/(shell)/sources/[source_id]/manga/[manga_id]/page.tsx`, pada awal `useEffect` sebelum IIFE async:
- Panggil `setMissing(false);` dan `setData(null);`.
- Pastikan juga `<MangaHeader key={manga.id} manga={manga} />` memakai `key={manga.id}` agar state lokal `inLibrary` di `MangaHeader` ikut ter-reset saat berpindah manga.

- [ ] **Step 2: Reset `failed` dan `data` di `ReadPage`**

Di `frontend/src/app/(shell)/read/[source_id]/[manga_id]/[chapter_id]/page.tsx`, pada awal `useEffect` sebelum IIFE async:
- Panggil `setFailed(false);` dan `setData(null);`.

- [ ] **Step 3: Verifikasi TypeScript dan production build**

Run: `cd frontend && npx tsc --noEmit && npm run build`
Expected: Exit code 0, clean compile.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/app/\(shell\)/sources/\[source_id\]/manga/\[manga_id\]/page.tsx frontend/src/app/\(shell\)/read/\[source_id\]/\[manga_id\]/\[chapter_id\]/page.tsx
git commit -m "fix(frontend): reset error and data state when manga or chapter id changes"
```

---

### Task 3: [Must Fix #3] Samakan format timestamp `expires_at` dengan SQLite `datetime('now')`

**Files:**
- Modify: `backend/app/routers/auth.py:33-35,61-65,93-100,137-142`
- Modify: `backend/app/deps.py:69-74`
- Test: `backend/tests/test_auth.py`

**Interfaces:**
- Consumes: `config.settings.session_ttl_days`
- Produces: Session `expires_at` disimpan sebagai UTC string `YYYY-MM-DD HH:MM:SS` dan dibandingkan memakai `datetime(s.expires_at) > datetime('now')`

- [ ] **Step 1: Tulis failing test untuk sesi yang kedaluwarsa pada hari UTC yang sama**

Tambahkan ke `backend/tests/test_auth.py`:

```python
@pytest.mark.asyncio
async def test_expired_session_same_utc_day_rejected(db_path):
    """Session expired earlier on the same UTC calendar day must return 401."""
    from datetime import datetime, timedelta, timezone
    from app.db.session import get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        username = _unique_username()
        reg = await ac.post("/api/auth/register", json={"username": username, "password": PASSWORD})
        token = reg.cookies.get("session_token")
        # Force expiry 1 second in the past in ISO format (with 'T'), same UTC day if > 00:00:01
        past_iso = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
        async with get_db() as conn:
            await conn.execute(
                "UPDATE sessions SET expires_at = ? WHERE token = ?",
                (past_iso, token),
            )
            await conn.commit()
        me = await ac.get("/api/auth/me", headers={"Cookie": f"session_token={token}"})
        assert me.status_code == 401
        lib = await ac.get("/api/library", headers={"Cookie": f"session_token={token}"})
        assert lib.status_code == 401
```

- [ ] **Step 2: Jalankan test untuk memverifikasi gagal**

Run: `cd backend && .venv/bin/pytest tests/test_auth.py::test_expired_session_same_utc_day_rejected -v`
Expected: FAIL (`assert 200 == 401` karena `'T'` > `' '` pada perbandingan string SQLite).

- [ ] **Step 3: Perbaiki penyimpanan & perbandingan `expires_at` di `auth.py` dan `deps.py`**

1. Di `backend/app/routers/auth.py`:
   - Ubah `_expires_at() -> str` (atau saat insert) agar menghasilkan `(datetime.now(timezone.utc) + timedelta(days=config.settings.session_ttl_days)).strftime("%Y-%m-%d %H:%M:%S")`.
   - Di `login`: ubah cleanup query menjadi `"DELETE FROM sessions WHERE datetime(expires_at) < datetime('now')"`.
   - Di `me`: ubah filter menjadi `"WHERE s.token = ? AND datetime(s.expires_at) > datetime('now')"`.
2. Di `backend/app/deps.py:L72`:
   - Ubah filter menjadi `"WHERE s.token = ? AND datetime(s.expires_at) > datetime('now')"`.

- [ ] **Step 4: Jalankan test untuk memverifikasi lulus**

Run: `cd backend && .venv/bin/pytest tests/test_auth.py -v`
Expected: Semua test di `test_auth.py` PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/routers/auth.py backend/app/deps.py backend/tests/test_auth.py
git commit -m "fix(auth): normalize session expires_at format and datetime comparison"
```

---

### Task 4: [Should Fix #4] Tambah error handling & refresh di BrowsePage dan SettingsPage

**Files:**
- Modify: `frontend/src/app/(shell)/browse/page.tsx:6-59`
- Modify: `frontend/src/app/(shell)/settings/page.tsx:5-42`

**Interfaces:**
- Consumes: `browseCatalog`, `installExtension`, `syncCatalog`, `getSetting`, `setSetting` from `@/lib/api.client`
- Produces: UI error feedback & list refresh pada `BrowsePage` dan `SettingsPage`

- [ ] **Step 1: Perbaiki `BrowsePage` (`frontend/src/app/(shell)/browse/page.tsx`)**

1. Tambah state `error` (`string`) dan `installingPkg` (`string | null`).
2. Pada `handleSync`: reset `setError('')` di awal, isi `setError(...)` di `catch`.
3. Pada `handleInstall(pkg: string)`:
   - Set `setError('')` dan `setInstallingPkg(pkg)`.
   - Dalam `try`: `await installExtension(pkg);` lalu refresh `setSources(await browseCatalog({ q: searchParams.q, language: searchParams.language }));`.
   - Dalam `catch (err)`: `setError(err instanceof Error ? err.message : 'Install failed')`.
   - Dalam `finally`: `setInstallingPkg(null)`.
4. Disable tombol Install saat `installingPkg === s.package_name` dan tampilkan banner `{error && <p className="text-red-500 text-sm">{error}</p>}`.

- [ ] **Step 2: Perbaiki `SettingsPage` (`frontend/src/app/(shell)/settings/page.tsx`)**

1. Tambah state `error` (`string`) dan `saving` (`boolean`).
2. Bungkus panggilan `getSetting` di `useEffect` dengan `try/catch` (gunakan flag `cancelled`) dan isi `setError(...)` jika gagal.
3. Bungkus `handleTheme` dan `handleNsfw` dengan `try/catch/finally` (`setSaving(true)` -> `await setSetting(...)` -> update state -> `catch` set `error` -> `finally` `setSaving(false)`), dan disable button saat `saving`.
4. Render `{error && <p className="text-red-500 text-sm">{error}</p>}`.

- [ ] **Step 3: Verifikasi TypeScript dan production build**

Run: `cd frontend && npx tsc --noEmit && npm run build`
Expected: Exit code 0, clean compile.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/app/\(shell\)/browse/page.tsx frontend/src/app/\(shell\)/settings/page.tsx
git commit -m "fix(frontend): handle errors and refresh browse/settings actions"
```

---

### Task 5: [Should Fix #5] Tambah unit test untuk `Settings._parse_str_list`, password >72 byte, dan `APIError` JSON shape

**Files:**
- Create: `backend/tests/test_config.py`
- Modify: `backend/tests/test_auth.py`

**Interfaces:**
- Consumes: `Settings` from `app.config`; `/api/auth/register`, `/api/auth/login`, `/api/auth/me`
- Produces: Regression coverage untuk `.env` list parsing, `bcrypt` truncation >72 byte, dan format `{"error": {"code": ..., "message": ...}}`

- [ ] **Step 1: Buat `backend/tests/test_config.py`**

Tulis test berikut:

```python
from app.config import Settings


def test_parse_str_list_comma_separated():
    s = Settings(_env_file=None, cors_origins="http://a.test, http://b.test", proxy_allowed_hosts="cdn.a.org,cdn.b.org")
    assert s.cors_origins == ["http://a.test", "http://b.test"]
    assert s.proxy_allowed_hosts == ["cdn.a.org", "cdn.b.org"]


def test_parse_str_list_json_array():
    s = Settings(_env_file=None, cors_origins='["http://localhost:3000"]', proxy_allowed_hosts='["img.example.com"]')
    assert s.cors_origins == ["http://localhost:3000"]
    assert s.proxy_allowed_hosts == ["img.example.com"]


def test_parse_str_list_empty_string():
    s = Settings(_env_file=None, cors_origins="  ", proxy_allowed_hosts="")
    assert s.cors_origins == []
    assert s.proxy_allowed_hosts == []
```

- [ ] **Step 2: Tambahkan test password >72 byte dan assertion `error.code` di `backend/tests/test_auth.py`**

1. Pada `test_register_duplicate_username`, `test_login_wrong_password`, `test_me_unauthenticated`, tambahkan assertion `r.json()["error"]["code"]` (`"username_taken"`, `"invalid_credentials"`, `"not_authenticated"`).
2. Tambahkan test:

```python
@pytest.mark.asyncio
async def test_register_and_login_password_over_72_bytes(db_path):
    """Passwords longer than 72 bytes must not crash bcrypt>=5.0."""
    long_pw = "a" * 80
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        username = _unique_username()
        reg = await ac.post("/api/auth/register", json={"username": username, "password": long_pw})
        assert reg.status_code == 200
        log = await ac.post("/api/auth/login", json={"username": username, "password": long_pw})
        assert log.status_code == 200
        bad = await ac.post("/api/auth/login", json={"username": username, "password": ("a" * 71) + "b"})
        assert bad.status_code == 401
```

- [ ] **Step 3: Jalankan test backend**

Run: `cd backend && .venv/bin/pytest tests/test_config.py tests/test_auth.py -v`
Expected: Semua test PASS.

- [ ] **Step 4: Commit**

```bash
git add backend/tests/test_config.py backend/tests/test_auth.py
git commit -m "test(backend): cover Settings list parsing, >72-byte bcrypt passwords, and APIError codes"
```

---

### Task 6: [Should Fix #6 & #7] Hapus dead code `api.ts`, dedup auth/session backend, dan perbaiki double-login di RegisterPage

**Files:**
- Delete: `frontend/src/lib/api.ts`
- Modify: `frontend/src/app/register/page.tsx:11,35-45`
- Modify: `backend/app/deps.py:59-78`
- Modify: `backend/app/routers/auth.py:37-146`

**Interfaces:**
- Consumes: `get_current_user` from `app.deps`; `useAuth` from `@/lib/auth`
- Produces:
  - `get_current_user(request: Request) -> dict` returning `{"id": int, "username": str, "created_at": str}`
  - `_issue_session(conn: aiosqlite.Connection, user_id: int, response: Response) -> None` in `backend/app/routers/auth.py`

- [ ] **Step 1: Pastikan `frontend/src/lib/api.ts` tidak punya caller lalu hapus**

Run: `grep -rn "@/lib/api['\"]" frontend/src`
Expected: Tidak ada output (0 match). Lalu hapus `frontend/src/lib/api.ts`.

- [ ] **Step 2: Hilangkan double-login di `frontend/src/app/register/page.tsx`**

Di `frontend/src/app/register/page.tsx`:
- Ganti `const { login, isAuthenticated } = useAuth();` menjadi `const { checkSession, isAuthenticated } = useAuth();`.
- Setelah `POST /api/auth/register` sukses (`res.ok`), panggil `await checkSession();` menggantikan `await login(username, password);`.

- [ ] **Step 3: Dedup `get_current_user`, `me`, dan `_issue_session` di backend**

1. Di `backend/app/deps.py`:
   - Ubah query di `get_current_user` untuk ikut mengambil `u.created_at AS created_at` dan kembalikan `{"id": row["id"], "username": row["username"], "created_at": row["created_at"]}`.
2. Di `backend/app/routers/auth.py`:
   - Import `Depends` dari `fastapi` dan `get_current_user` dari `app.deps`.
   - Ekstrak `async def _issue_session(conn, user_id: int, response: Response) -> None` untuk membuat token, menyimpan ke `sessions`, dan memanggil `response.set_cookie(...)`, lalu panggil dari `register` dan `login`.
   - Sederhanakan `@router.get("/me")` menjadi:
     ```python
     @router.get("/me")
     async def me(current_user: dict = Depends(get_current_user)) -> dict:
         return current_user
     ```

- [ ] **Step 4: Verifikasi penuh backend & frontend**

Run: `cd backend && .venv/bin/pytest -v && cd ../frontend && npx tsc --noEmit && npm run build`
Expected: Seluruh backend tests PASS, `tsc --noEmit` exit 0, `npm run build` exit 0.

- [ ] **Step 5: Commit**

```bash
git add -A frontend/src/lib/api.ts frontend/src/app/register/page.tsx backend/app/deps.py backend/app/routers/auth.py
git commit -m "refactor: remove unused server api.ts, avoid double login on register, deduplicate auth session logic"
```
