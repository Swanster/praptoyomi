# Login System Design — Komik Reader

Date: 2026-08-30

---

## Overview

Add a login system so each user has their own manga library, stored in a local SQLite database on the user's device. Supports offline reading.

**Auth model:** Cookie-based session tokens (no JWT, no localStorage).  
**Database:** SQLite at a configurable path (`KOMIK_DB_PATH`, default `./data/komik.db`).  
**Login form:** Username + password.

---

## 1. Database Schema Changes

### New `users` table

```sql
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

### New `sessions` table

```sql
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    expires_at DATETIME NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
```

### Add `user_id` to existing user-scoped tables

SQLite does not support dropping columns or modifying primary keys via `ALTER TABLE`.
The migration uses the **table-recreate pattern**: create a new table with the desired schema,
copy existing data, drop the old table, rename.

All existing rows are assigned to a default user (`id=1`) created on first migration run.
New users get their own `user_id` on registration.

```sql
-- 1. Create new tables with user_id as part of the PK
CREATE TABLE users_new (...);           -- as above
CREATE TABLE sessions_new (...);         -- as above

-- 2. Recreate library_manga with user_id in PK
CREATE TABLE library_manga_new (
    user_id INTEGER NOT NULL,
    source_id TEXT NOT NULL,
    manga_id INTEGER NOT NULL,
    added_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, source_id, manga_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
INSERT INTO library_manga_new (user_id, source_id, manga_id, added_at)
    SELECT 1, source_id, manga_id, added_at FROM library_manga;

-- 3. Recreate reading_progress with user_id in PK
CREATE TABLE reading_progress_new (
    user_id INTEGER NOT NULL,
    source_id TEXT NOT NULL,
    manga_id INTEGER NOT NULL,
    chapter_id INTEGER NOT NULL,
    last_page INTEGER NOT NULL DEFAULT 0,
    page_count INTEGER NOT NULL DEFAULT 0,
    is_completed INTEGER NOT NULL DEFAULT 0,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, source_id, manga_id, chapter_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (chapter_id) REFERENCES chapters(id) ON DELETE CASCADE
);
INSERT INTO reading_progress_new (user_id, source_id, manga_id, chapter_id, last_page, page_count, is_completed, updated_at)
    SELECT 1, source_id, manga_id, chapter_id, last_page, page_count, is_completed, updated_at FROM reading_progress;

-- 4. Recreate app_settings with user_id in PK
CREATE TABLE app_settings_new (
    user_id INTEGER NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, key)
);
INSERT INTO app_settings_new (user_id, key, value, updated_at)
    SELECT 1, key, value, updated_at FROM app_settings;

-- 5. Drop old tables, rename new ones
DROP TABLE library_manga;
DROP TABLE reading_progress;
DROP TABLE app_settings;
ALTER TABLE library_manga_new RENAME TO library_manga;
ALTER TABLE reading_progress_new RENAME TO reading_progress;
ALTER TABLE app_settings_new RENAME TO app_settings;
```

All existing queries add `WHERE user_id = ?` and use the new composite PKs.

**Migration strategy:** On first run after schema change, auto-create a default user (`id=1`) so existing data maps to that user. New users create their own rows on registration.

---

## 2. Backend — Auth Router

**File:** `backend/app/routers/auth.py`

### Endpoints

| Method | Path | Body | Response |
|--------|------|------|----------|
| `POST` | `/api/auth/register` | `{username, password}` | `{ok, username}` + set session cookie |
| `POST` | `/api/auth/login` | `{username, password}` | `{ok, username}` + set session cookie |
| `POST` | `/api/auth/logout` | — | `{ok}` + clear session cookie |
| `GET` | `/api/auth/me` | — | `{id, username, created_at}` |

### Password hashing

- Library: `passlib[bcrypt]` or `bcrypt`
- Hash: `bcrypt.hash(password)` on register/login
- Verify: `bcrypt.verify(password, stored_hash)`

### Session tokens

- 32-byte cryptographically random hex string (`secrets.token_hex(32)`)
- Valid for `session_ttl_days` (configurable, default 30)
- Stored in `sessions` table with `expires_at`
- Old expired sessions cleaned up on each login/register

### Cookie settings

- `HttpOnly: true` — not accessible from JavaScript
- `SameSite: Lax` — CSRF protection
- `Path: /api` — sent only on API calls
- `Max-Age: 30 days` — matches session TTL
- Secure flag omitted for local HTTP development; could be env-configurable

---

## 3. Backend — Config & Dependencies

### `config.py` additions

```python
# No session_secret needed — we use random hex tokens stored in the sessions table.
```

### `.env.example` additions

```
KOMIK_DB_PATH=./data/komik.db
KOMIK_SESSION_TTL_DAYS=30
```

### New dependencies

- `passlib[bcrypt]` — password hashing
- `secrets` (stdlib) — token generation



---

## 4. Backend — Existing Router Updates

Every router that accesses user-scoped data must pass `user_id`:

### Dependency injection

```python
from fastapi import Request, HTTPException

async def get_current_user(request: Request) -> dict:
    token = request.cookies.get("session_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    # Look up session in DB, return user_id and username
    # Raise 401 if session missing or expired
```

### Updated endpoints

- `GET /api/library` → `WHERE user_id = ? ORDER BY added_at DESC`
- `POST /api/library/{source_id}/{manga_id}` → insert with `user_id`
- `DELETE /api/library/{source_id}/{manga_id}` → delete where `user_id = ?`
- `GET /api/progress/continue` → `WHERE user_id = ?`
- `POST /api/progress` → upsert with `user_id`
- `GET /api/settings/{key}` → `WHERE user_id = ?`
- `PUT /api/settings/{key}` → upsert with `user_id`

### New auth-only endpoints

- `GET /api/auth/me` — read session cookie → look up user
- `POST /api/auth/register` — hash password, insert user, create session
- `POST /api/auth/login` — verify password, create session, set cookie
- `POST /api/auth/logout` — delete session, clear cookie

---

## 5. Frontend — Login Page

**File:** `frontend/src/app/login/page.tsx`

Form with:
- Username text input
- Password password input
- Submit button ("Log in" / "Register" depending on mode)
- "Don't have an account? Register" link when in login mode
- Error message display

**Auth state provider** (`frontend/src/lib/auth.ts`):

```typescript
// Checks GET /api/auth/me on mount (cookie is sent automatically)
// Returns { user, loading, login, logout, isAuthenticated }
```

- No localStorage token management — the browser handles the cookie
- On page load, calls `GET /api/auth/me` to check session validity
- If valid, user is authenticated; if not, redirect to `/login`

---

## 6. Frontend — Auth Guard & Layout

### `frontend/src/app/(shell)/layout.tsx`

- Server component that calls `GET /api/auth/me`
- If unauthenticated and path is not `/login`, redirect to `/login`
- If authenticated and path is `/login`, redirect to `/`
- Sidebar and Topbar render only when authenticated

### `frontend/src/app/layout.tsx`

- No changes needed — root layout stays the same
- The `(shell)` layout handles the auth guard

### Sidebar update

When authenticated, replace or supplement the nav entries:
- Keep: Home, Sources, Browse, Settings
- Add: Logout button

---

## 7. Data Flow

```
1. User opens app → browser loads /login
2. POST /api/auth/login → server verifies password → creates session → sets HttpOnly cookie
3. Browser redirects to /
4. (shell) layout calls GET /api/auth/me → cookie sent automatically → server validates → returns user
5. All subsequent API calls include the cookie automatically
6. Every user-scoped query filters by user_id from the session
7. POST /api/auth/logout → server deletes session → clears cookie → redirect to /login
```

---

## 8. Error Handling

| Scenario | Response |
|----------|----------|
| Username already exists on register | `409 Conflict` — `{error: {message: "Username already taken"}}` |
| Wrong password on login | `401 Unauthorized` — `{error: {message: "Invalid credentials"}}` |
| No session on protected route | `401 Unauthorized` — redirect to `/login` |
| Expired session | `401 Unauthorized` — clear cookie, redirect to `/login` |

---

## 9. Security Notes

- Passwords never stored in plaintext — always bcrypt-hashed
- Session tokens are cryptographically random (32 bytes)
- `HttpOnly` cookie prevents XSS token theft
- `SameSite=Lax` mitigates CSRF for same-origin app
- No session state in client-side storage
- Database file path configurable via env — can be placed anywhere on the user's filesystem

---

## 10. Files to Create / Modify

### Backend
- **Create:** `backend/app/routers/auth.py`
- **Create:** `backend/app/schemas/auth.py`
- **Modify:** `backend/app/db/schema.sql` — add `users`, `sessions`, add `user_id` columns
- **Modify:** `backend/app/config.py` — add session settings
- **Modify:** `backend/app/main.py` — include auth router
- **Modify:** `backend/app/routers/library.py`, `progress.py`, `settings.py` — add `user_id` filter
- **Modify:** `backend/app/deps.py` — add `get_current_user` dependency

### Frontend
- **Create:** `frontend/src/app/login/page.tsx`
- **Create:** `frontend/src/lib/auth.ts` — auth state management
- **Modify:** `frontend/src/app/(shell)/layout.tsx` — auth guard
- **Modify:** `frontend/src/components/layout/Sidebar.tsx` — add logout entry
- **Modify:** `frontend/src/lib/api.ts` — no structural changes (cookies auto-sent)

### Config
- **Modify:** `.env.example` — add auth settings
