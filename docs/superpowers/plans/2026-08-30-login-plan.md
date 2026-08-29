# Login System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add cookie-based login so each user has their own manga library stored in a local SQLite database.

**Architecture:** Backend adds a `users` and `sessions` table, a new `/api/auth/*` router with bcrypt password hashing and `HttpOnly` cookie session tokens. All existing user-scoped endpoints filter by `user_id` from the session cookie. Frontend adds a login page, an auth state provider, and an auth guard on the shell layout.

**Tech Stack:** FastAPI + aiosqlite (backend), Next.js 14 App Router + TanStack Query (frontend), bcrypt via `passlib[bcrypt]`.

## Global Constraints

- Python >=3.12, FastAPI, aiosqlite, pydantic v2, pydantic-settings
- Frontend: Next.js 14, TypeScript, Tailwind CSS, shadcn/ui, TanStack Query v5, Zustand
- DB path configurable via `KOMIK_DB_PATH` env (default `./data/komik.db`)
- Cookie name: `session_token`, `HttpOnly`, `SameSite=Lax`, path `/api`, max-age 30 days
- Session tokens: `secrets.token_hex(32)`, TTL 30 days
- No `session_secret` config — tokens are random hex strings stored in the `sessions` table
- All user-scoped queries must include `WHERE user_id = ?`

---

## File Structure

### Create
- `backend/app/routers/auth.py` — auth endpoints (register, login, logout, me)
- `backend/app/schemas/auth.py` — Pydantic schemas for auth requests/responses
- `frontend/src/app/login/page.tsx` — login/register page
- `frontend/src/lib/auth.ts` — auth state management (calls `GET /api/auth/me`)

### Modify
- `backend/app/db/schema.sql` — add `users`, `sessions`, add `user_id` columns to existing tables
- `backend/app/config.py` — add `session_ttl_days` setting
- `backend/pyproject.toml` — add `passlib[bcrypt]` dependency
- `backend/app/main.py` — include auth router
- `backend/app/deps.py` — add `get_current_user` dependency
- `backend/app/routers/library.py` — add `user_id` filter
- `backend/app/routers/progress.py` — add `user_id` filter
- `backend/app/routers/settings.py` — add `user_id` filter
- `backend/app/routers/manga.py` — add `user_id` filter if applicable
- `frontend/src/app/(shell)/layout.tsx` — auth guard redirect
- `frontend/src/components/layout/Sidebar.tsx` — add logout entry
- `frontend/src/lib/api.ts` — add `login`, `logout`, `register` API functions
- `.env.example` — add `KOMIK_SESSION_TTL_DAYS`

---

## Task 1: Database schema — users, sessions, user_id columns

**Files:**
- Modify: `backend/app/db/schema.sql`

**Interfaces:**
- Consumes: nothing (first task)
- Produces: new `users`, `sessions` tables; `user_id` column on `library_manga`, `reading_progress`, `app_settings`

- [ ] **Step 1: Write the schema migration SQL**

Replace the `ALTER TABLE` statements in `schema.sql` with the table-recreate pattern for SQLite:

```sql
-- Add users table (new)
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Add sessions table (new)
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    expires_at DATETIME NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Add user_id to library_manga via table-recreate
CREATE TABLE library_manga_new (
    user_id INTEGER NOT NULL DEFAULT 1,
    source_id TEXT NOT NULL,
    manga_id INTEGER NOT NULL,
    added_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, source_id, manga_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
INSERT INTO library_manga_new (user_id, source_id, manga_id, added_at)
    SELECT 1, source_id, manga_id, added_at FROM library_manga;
DROP TABLE library_manga;
ALTER TABLE library_manga_new RENAME TO library_manga;

-- Add user_id to reading_progress via table-recreate
CREATE TABLE reading_progress_new (
    user_id INTEGER NOT NULL DEFAULT 1,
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
DROP TABLE reading_progress;
ALTER TABLE reading_progress_new RENAME TO reading_progress;

-- Add user_id to app_settings via table-recreate
CREATE TABLE app_settings_new (
    user_id INTEGER NOT NULL DEFAULT 1,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, key)
);
INSERT INTO app_settings_new (user_id, key, value, updated_at)
    SELECT 1, key, value, updated_at FROM app_settings;
DROP TABLE app_settings;
ALTER TABLE app_settings_new RENAME TO app_settings;

CREATE INDEX IF NOT EXISTS idx_library_user ON library_manga(user_id);
CREATE INDEX IF NOT EXISTS idx_progress_user ON reading_progress(user_id);
CREATE INDEX IF NOT EXISTS idx_settings_user ON app_settings(user_id);
```

- [ ] **Step 2: Verify schema loads correctly**

Run: `cd /home/swanster/projects/komik && python -c "
from app.db.session import init_db
import asyncio
asyncio.run(init_db())
print('Schema applied OK')
"`

Expected: No errors, `./data/komik.db` now has `users`, `sessions`, and `library_manga` with `user_id`.

- [ ] **Step 3: Commit**

```bash
git add backend/app/db/schema.sql
git commit -m "feat: add users and sessions tables with user_id columns"
```

---

## Task 2: Backend config & dependencies

**Files:**
- Modify: `backend/app/config.py`
- Modify: `backend/pyproject.toml`
- Modify: `.env.example`

**Interfaces:**
- Consumes: nothing (setup task)
- Produces: `session_ttl_days` config setting, `passlib[bcrypt]` in dependencies

- [ ] **Step 1: Add session_ttl_days to config.py**

Add to `Settings` class in `backend/app/config.py`:
```python
session_ttl_days: int = Field(default=30, alias="KOMIK_SESSION_TTL_DAYS")
```

- [ ] **Step 2: Add passlib[bcrypt] to pyproject.toml**

Add `"passlib[bcrypt]>=1.7"` to the `dependencies` list in `backend/pyproject.toml`.

- [ ] **Step 3: Update .env.example**

Add to `.env.example`:
```
KOMIK_SESSION_TTL_DAYS=30
```

- [ ] **Step 4: Install new dependency**

Run: `cd /home/swanster/projects/komik/backend && pip install passlib[bcrypt]`

Expected: `passlib` and `bcrypt` installed without errors.

- [ ] **Step 5: Commit**

```bash
git add backend/app/config.py backend/pyproject.toml .env.example
git commit -m "feat: add session_ttl_days config and passlib dependency"
```

---

## Task 3: Backend auth schemas

**Files:**
- Create: `backend/app/schemas/auth.py`

**Interfaces:**
- Consumes: nothing
- Produces: `UserOut`, `AuthResponse`, `LoginRequest`, `RegisterRequest` Pydantic models

- [ ] **Step 1: Write auth schemas**

Create `backend/app/schemas/auth.py`:
```python
from pydantic import BaseModel, Field

class RegisterRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=6, max_length=128)

class LoginRequest(BaseModel):
    username: str
    password: str

class UserOut(BaseModel):
    id: int
    username: str
    created_at: str

class AuthResponse(BaseModel):
    ok: bool
    username: str
```

- [ ] **Step 2: Verify schemas import**

Run: `cd /home/swanster/projects/komik/backend && python -c "from app.schemas.auth import RegisterRequest, LoginRequest, UserOut, AuthResponse; print('OK')"`

Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add backend/app/schemas/auth.py
git commit -m "feat: add auth Pydantic schemas"
```

---

## Task 4: Backend auth router

**Files:**
- Create: `backend/app/routers/auth.py`

**Interfaces:**
- Consumes: `app/schemas/auth.py` schemas, `app/config.py`, `app/db/session.py`
- Produces: `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`

- [ ] **Step 1: Write the auth router**

Create `backend/app/routers/auth.py`:
```python
from __future__ import annotations
import secrets
import hashlib
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request, HTTPException, Response
from passlib.hash import bcrypt

from app import config
from app.db.session import get_db
from app.schemas.auth import RegisterRequest, LoginRequest, UserOut, AuthResponse

router = APIRouter(prefix="/auth", tags=["auth"])


def _hash_password(password: str) -> str:
    return bcrypt.hash(password)


def _verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.verify(password, password_hash)


def _make_token() -> str:
    return secrets.token_hex(32)


def _expires_at() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=config.settings.session_ttl_days)


@router.post("/register")
async def register(
    body: RegisterRequest,
    db = Depends(get_db),
    response: Response,
) -> dict:
    async with db() as conn:
        cur = await conn.execute(
            "SELECT id FROM users WHERE username = ?", (body.username,)
        )
        if await cur.fetchone():
            raise HTTPException(status_code=409, detail="Username already taken")
        password_hash = _hash_password(body.password)
        await conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (body.username, password_hash),
        )
        await conn.commit()
        cur = await conn.execute(
            "SELECT id, username, created_at FROM users WHERE username = ?",
            (body.username,),
        )
        row = await cur.fetchone()
        user = dict(row)
        token = _make_token()
        expires = _expires_at()
        await conn.execute(
            "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
            (token, user["id"], expires.isoformat()),
        )
        await conn.commit()
        response.set_cookie(
            key="session_token",
            value=token,
            httponly=True,
            samesite="Lax",
            path="/api",
            max_age=config.settings.session_ttl_days * 86400,
        )
        return AuthResponse(ok=True, username=user["username"]).model_dump()


@router.post("/login")
async def login(
    body: LoginRequest,
    db = Depends(get_db),
    response: Response,
) -> dict:
    async with db() as conn:
        cur = await conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (body.username,),
        )
        row = await cur.fetchone()
        if not row or not _verify_password(body.password, row["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        user = {"id": row["id"], "username": row["username"]}
        token = _make_token()
        expires = _expires_at()
        await conn.execute(
            "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
            (token, user["id"], expires.isoformat()),
        )
        await conn.execute(
            "DELETE FROM sessions WHERE expires_at < datetime('now')"
        )
        await conn.commit()
        response.set_cookie(
            key="session_token",
            value=token,
            httponly=True,
            samesite="Lax",
            path="/api",
            max_age=config.settings.session_ttl_days * 86400,
        )
        return AuthResponse(ok=True, username=user["username"]).model_dump()


@router.post("/logout")
async def logout(
    request: Request,
    db = Depends(get_db),
    response: Response,
) -> dict:
    token = request.cookies.get("session_token")
    if token:
        async with db() as conn:
            await conn.execute(
                "DELETE FROM sessions WHERE token = ?", (token,)
            )
            await conn.commit()
    response.delete_cookie(key="session_token", path="/api")
    return {"ok": True}


@router.get("/me")
async def me(
    request: Request,
    db = Depends(get_db),
) -> dict:
    token = request.cookies.get("session_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    async with db() as conn:
        cur = await conn.execute(
            "SELECT s.user_id, u.username, u.created_at "
            "FROM sessions s JOIN users u ON s.user_id = u.id "
            "WHERE s.token = ? AND s.expires_at > datetime('now')",
            (token,),
        )
        row = await cur.fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return {"id": row["id"], "username": row["username"], "created_at": row["created_at"]}
```

- [ ] **Step 2: Verify auth router imports**

Run: `cd /home/swanster/projects/komik/backend && python -c "from app.routers.auth import router; print('OK')"`

Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add backend/app/routers/auth.py
git commit -m "feat: add auth router with register, login, logout, me"
```

---

## Task 5: Backend get_current_user dependency & main.py

**Files:**
- Modify: `backend/app/deps.py`
- Modify: `backend/app/main.py`

**Interfaces:**
- Consumes: `app/routers/auth.py` session lookup logic
- Produces: `get_current_user` dependency function, auth router included in main

- [ ] **Step 1: Add get_current_user to deps.py**

Add to `backend/app/deps.py`:
```python
from fastapi import Request, HTTPException, Depends
from app.db.session import get_db

async def get_current_user(
    request: Request,
    db = Depends(get_db),
) -> dict:
    token = request.cookies.get("session_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    async with db() as conn:
        cur = await conn.execute(
            "SELECT s.user_id, u.username, u.created_at "
            "FROM sessions s JOIN users u ON s.user_id = u.id "
            "WHERE s.token = ? AND s.expires_at > datetime('now')",
            (token,),
        )
        row = await cur.fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return {"user_id": row["id"], "username": row["username"]}
```

- [ ] **Step 2: Include auth router in main.py**

Add `auth` to the import list and `app.include_router` call in `backend/app/main.py`:

Import line change:
```python
from app.routers import (
    health, sources, manga, chapter, page as page_router,
    library, progress,
    settings as settings_router, extensions, catalog, proxy,
    manga_thumbnail, auth,
)
```

Add after the other `include_router` calls:
```python
app.include_router(auth.router, prefix="/api")
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/deps.py backend/app/main.py
git commit -m "feat: add get_current_user dependency and include auth router"
```

---

## Task 6: Backend router updates — add user_id filter

**Files:**
- Modify: `backend/app/routers/library.py`
- Modify: `backend/app/routers/progress.py`
- Modify: `backend/app/routers/settings.py`
- Modify: `backend/app/routers/manga.py` (if it has user-scoped queries)

**Interfaces:**
- Consumes: `get_current_user` dependency from `app/deps.py`
- Produces: All queries filtered by `user_id`

- [ ] **Step 1: Update library.py**

Modify `backend/app/routers/library.py` — add `user_id` to all queries:

```python
@router.get("")
async def get_library(
    current_user: dict = Depends(get_current_user),
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> list[dict]:
    return await lib.list_library(
        user_id=current_user["user_id"],
        suwayomi=suwayomi,
        cache=cache,
    )

@router.post("/{source_id}/{manga_id}", status_code=201)
async def add(
    source_id: str, manga_id: int,
    current_user: dict = Depends(get_current_user),
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    cache.invalidate_prefix("manga")
    await lib.add_to_library(source_id, manga_id, user_id=current_user["user_id"], suwayomi=suwayomi)
    return {"ok": True, "source_id": source_id, "manga_id": manga_id}

@router.delete("/{source_id}/{manga_id}")
async def remove(
    source_id: str, manga_id: int,
    current_user: dict = Depends(get_current_user),
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    cache.invalidate_prefix("manga")
    await lib.remove_from_library(source_id, manga_id, user_id=current_user["user_id"], suwayomi=suwayomi)
    return {"ok": True}
```

- [ ] **Step 2: Update library service to accept user_id**

Modify `backend/app/services/library.py` — add `user_id` parameter to all functions and use it in SQL queries:

```python
async def add_to_library(source_id: str, manga_id: int, user_id: int, suwayomi_client) -> dict:
    res = await suwayomi_client.set_in_library(manga_id, True)
    async with get_db() as conn:
        await conn.execute(
            "INSERT OR IGNORE INTO library_manga (user_id, source_id, manga_id) VALUES (?, ?, ?)",
            (user_id, source_id, manga_id),
        )
        await conn.commit()
    return res

async def remove_from_library(source_id: str, manga_id: int, user_id: int, suwayomi_client) -> dict:
    res = await suwayomi_client.set_in_library(manga_id, False)
    async with get_db() as conn:
        await conn.execute(
            "DELETE FROM library_manga WHERE user_id=? AND source_id=? AND manga_id=?",
            (user_id, source_id, manga_id),
        )
        await conn.commit()
    return res

async def list_library(user_id: int, suwayomi=None, cache=None) -> list[dict]:
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT source_id, manga_id, added_at FROM library_manga WHERE user_id = ? ORDER BY added_at DESC",
            (user_id,),
        )
        rows = [dict(r) for r in await cur.fetchall()]
    # ... rest unchanged but uses rows as before
```

- [ ] **Step 3: Update progress.py**

Modify `backend/app/routers/progress.py` — add `current_user` dependency and pass `user_id`:

```python
async def list_continue_reading(
    current_user: dict = Depends(get_current_user),
    ...
) -> list[dict]:
    return await progress.list_continue_reading(
        user_id=current_user["user_id"], ...
    )
```

And update `backend/app/services/progress.py` similarly to accept and use `user_id`.

- [ ] **Step 4: Update settings.py**

Modify `backend/app/routers/settings.py` — add `current_user` dependency and pass `user_id` to all settings queries.

- [ ] **Step 5: Commit**

```bash
git add backend/app/routers/library.py backend/app/routers/progress.py backend/app/routers/settings.py backend/app/services/library.py backend/app/services/progress.py backend/app/services/settings.py
git commit -m "feat: add user_id filtering to all user-scoped endpoints"
```

---

## Task 7: Backend tests for auth

**Files:**
- Create: `backend/tests/test_auth.py`

**Interfaces:**
- Consumes: FastAPI test client against the app
- Produces: Tests for register, login, logout, me, protected endpoints

- [ ] **Step 1: Write auth tests**

Create `backend/tests/test_auth.py`:
```python
import pytest
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_register_new_user(client: AsyncClient):
    resp = await client.post("/api/auth/register", json={"username": "testuser", "password": "testpass123"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["username"] == "testuser"
    assert "session_token" in resp.cookies

@pytest.mark.asyncio
async def test_register_duplicate_username(client: AsyncClient):
    await client.post("/api/auth/register", json={"username": "testuser2", "password": "testpass123"})
    resp = await client.post("/api/auth/register", json={"username": "testuser2", "password": "testpass123"})
    assert resp.status_code == 409

@pytest.mark.asyncio
async def test_login_valid_credentials(client: AsyncClient):
    await client.post("/api/auth/register", json={"username": "testuser3", "password": "testpass123"})
    resp = await client.post("/api/auth/login", json={"username": "testuser3", "password": "testpass123"})
    assert resp.status_code == 200
    assert resp.json()["ok"] is True
    assert "session_token" in resp.cookies

@pytest.mark.asyncio
async def test_login_invalid_password(client: AsyncClient):
    await client.post("/api/auth/register", json={"username": "testuser4", "password": "testpass123"})
    resp = await client.post("/api/auth/login", json={"username": "testuser4", "password": "wrong"})
    assert resp.status_code == 401

@pytest.mark.asyncio
async def test_logout(client: AsyncClient):
    reg = await client.post("/api/auth/register", json={"username": "testuser5", "password": "testpass123"})
    token = reg.cookies["session_token"]
    resp = await client.post("/api/auth/logout", cookies={"session_token": token})
    assert resp.status_code == 200
    assert resp.json()["ok"] is True

@pytest.mark.asyncio
async def test_me_authenticated(client: AsyncClient):
    reg = await client.post("/api/auth/register", json={"username": "testuser6", "password": "testpass123"})
    token = reg.cookies["session_token"]
    resp = await client.get("/api/auth/me", cookies={"session_token": token})
    assert resp.status_code == 200
    assert resp.json()["username"] == "testuser6"

@pytest.mark.asyncio
async def test_me_unauthenticated(client: AsyncClient):
    resp = await client.get("/api/auth/me")
    assert resp.status_code == 401

@pytest.mark.asyncio
async def test_library_requires_auth(client: AsyncClient):
    resp = await client.get("/api/library")
    assert resp.status_code == 401
```

- [ ] **Step 2: Run tests to verify**

Run: `cd /home/swanster/projects/komik/backend && python -m pytest tests/test_auth.py -v`

Expected: All tests pass.

- [ ] **Step 3: Commit**

```bash
git add backend/tests/test_auth.py
git commit -m "test: add auth endpoint tests"
```

---

## Task 8: Frontend auth state provider

**Files:**
- Create: `frontend/src/lib/auth.ts`

**Interfaces:**
- Consumes: `GET /api/auth/me` endpoint
- Produces: `useAuth()` hook returning `{ user, isAuthenticated, login, logout, loading }`

- [ ] **Step 1: Write auth.ts**

Create `frontend/src/lib/auth.ts`:
```typescript
import { create } from 'zustand';

type User = { id: number; username: string; created_at: string };

type AuthState = {
  user: User | null;
  isAuthenticated: boolean;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  checkSession: () => Promise<void>;
};

export const useAuth = create<AuthState>((set) => ({
  user: null,
  isAuthenticated: false,
  loading: true,
  login: async (username, password) => {
    const res = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    });
    if (!res.ok) {
      const j = await res.json().catch(() => ({}));
      throw new Error(j?.error?.message ?? `HTTP ${res.status}`);
    }
    await useAuth.getState().checkSession();
  },
  logout: async () => {
    await fetch('/api/auth/logout', { method: 'POST' });
    set({ user: null, isAuthenticated: false, loading: false });
  },
  checkSession: async () => {
    try {
      const res = await fetch('/api/auth/me');
      if (res.ok) {
        const user = await res.json();
        set({ user, isAuthenticated: true, loading: false });
      } else {
        set({ user: null, isAuthenticated: false, loading: false });
      }
    } catch {
      set({ user: null, isAuthenticated: false, loading: false });
    }
  },
}));
```

- [ ] **Step 2: Verify TypeScript compiles**

Run: `cd /home/swanster/projects/komik/frontend && npx tsc --noEmit 2>&1 | head -20`

Expected: No type errors related to `auth.ts`.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/lib/auth.ts
git commit -m "feat: add auth state provider with zustand"
```

---

## Task 9: Frontend login page

**Files:**
- Create: `frontend/src/app/login/page.tsx`

**Interfaces:**
- Consumes: `useAuth` from `lib/auth.ts`
- Produces: Login form with username/password fields

- [ ] **Step 1: Write login page**

Create `frontend/src/app/login/page.tsx`:
```tsx
'use client';
import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/lib/auth';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

export default function LoginPage() {
  const router = useRouter();
  const { login, isAuthenticated, loading } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  if (!loading && isAuthenticated) {
    router.replace('/');
    return null;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      await login(username, password);
      router.replace('/');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed');
    }
  };

  return (
    <div className="flex items-center justify-center min-h-screen">
      <form onSubmit={handleSubmit} className="space-y-4 w-80">
        <h1 className="text-2xl font-bold">Log in</h1>
        {error && <p className="text-red-500 text-sm">{error}</p>}
        <div>
          <Label htmlFor="username">Username</Label>
          <Input
            id="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
          />
        </div>
        <div>
          <Label htmlFor="password">Password</Label>
          <Input
            id="password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </div>
        <Button type="submit" disabled={loading}>
          {loading ? 'Logging in...' : 'Log in'}
        </Button>
      </form>
    </div>
  );
}
```

- [ ] **Step 2: Verify the page compiles**

Run: `cd /home/swanster/projects/komik/frontend && npx tsc --noEmit 2>&1 | head -20`

Expected: No type errors.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/app/login/page.tsx
git commit -m "feat: add login page with username/password form"
```

---

## Task 10: Frontend auth guard & sidebar update

**Files:**
- Modify: `frontend/src/app/(shell)/layout.tsx`
- Modify: `frontend/src/components/layout/Sidebar.tsx`

**Interfaces:**
- Consumes: `useAuth` from `lib/auth.ts`
- Produces: Auth guard redirect, logout button in sidebar

- [ ] **Step 1: Update shell layout with auth guard**

Modify `frontend/src/app/(shell)/layout.tsx`:

```tsx
import type { ReactNode } from 'react';
export const runtime = 'edge';
import { Sidebar } from '@/components/layout/Sidebar';
import { Topbar } from '@/components/layout/Topbar';
import { useAuth } from '@/lib/auth';
import { redirect } from 'next/navigation';

export default function ShellLayout({ children }: { children: ReactNode }) {
  const { isAuthenticated, loading } = useAuth();
  if (!loading && !isAuthenticated) {
    redirect('/login');
  }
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

- [ ] **Step 2: Update Sidebar to include logout**

Modify `frontend/src/components/layout/Sidebar.tsx` — add logout button and import `useAuth`:

```tsx
'use client';
import Link from 'next/link';
import { BookOpen, Settings, Compass, Home, LogOut } from 'lucide-react';
import { useUiStore } from '@/stores/ui';
import { useAuth } from '@/lib/auth';
import { cn } from '@/lib/utils';
const nav = [
  { href: '/', label: 'Home', icon: Home },
  { href: '/sources', label: 'Sources', icon: Compass },
  { href: '/browse', label: 'Browse', icon: BookOpen },
  { href: '/settings', label: 'Settings', icon: Settings },
];
export function Sidebar() {
  const open = useUiStore((s) => s.sidebarOpen);
  const { logout, isAuthenticated } = useAuth();
  return (
    <aside className={cn('border-r border-zinc-800 h-screen sticky top-0 transition-all', open ? 'w-56' : 'w-14')}>
      <nav className="p-2 space-y-1">
        {nav.map(({ href, label, icon: Icon }) => (
          <Link key={href} href={href} className="flex items-center gap-2 p-2 rounded hover:bg-zinc-800">
            <Icon size={18} />{open && <span>{label}</span>}
          </Link>
        ))}
        {isAuthenticated && (
          <button onClick={logout} className="flex items-center gap-2 p-2 rounded hover:bg-zinc-800 w-full text-left">
            <LogOut size={18} />{open && <span>Logout</span>}
          </button>
        )}
      </nav>
    </aside>
  );
}
```

- [ ] **Step 3: Verify TypeScript compiles**

Run: `cd /home/swanster/projects/komik/frontend && npx tsc --noEmit 2>&1 | head -20`

Expected: No type errors.

- [ ] **Step 4: Commit**

```bash
git add 'frontend/src/app/(shell)/layout.tsx' frontend/src/components/layout/Sidebar.tsx
git commit -m "feat: add auth guard to shell layout and logout to sidebar"
```

---

## Task 11: Frontend API functions & integration test

**Files:**
- Modify: `frontend/src/lib/api.ts`
- Create: `backend/tests/test_integration.py`

**Interfaces:**
- Consumes: Auth endpoints, library endpoints
- Produces: API functions for login/logout/register, end-to-end integration test

- [ ] **Step 1: Add auth API functions to api.ts**

Add to `frontend/src/lib/api.ts`:
```typescript
export const register = (username: string, password: string) =>
  http<{ ok: boolean; username: string }>('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });

export const login = (username: string, password: string) =>
  http<{ ok: boolean; username: string }>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });

export const logout = () =>
  http<{ ok: boolean }>('/api/auth/logout', { method: 'POST' });

export const getMe = () =>
  http<{ id: number; username: string; created_at: string }>('/api/auth/me');
```

- [ ] **Step 2: Write integration test**

Create `backend/tests/test_integration.py`:
```python
@pytest.mark.asyncio
async def test_full_auth_flow(client: AsyncClient):
    # Register
    reg = await client.post("/api/auth/register", json={"username": "intuser", "password": "intpass123"})
    assert reg.status_code == 200
    token = reg.cookies["session_token"]

    # Verify session
    me = await client.get("/api/auth/me", cookies={"session_token": token})
    assert me.status_code == 200
    assert me.json()["username"] == "intuser"

    # Library should be empty for new user
    lib = await client.get("/api/library", cookies={"session_token": token})
    assert lib.status_code == 200
    assert lib.json() == []

    # Logout invalidates session
    logout = await client.post("/api/auth/logout", cookies={"session_token": token})
    assert logout.status_code == 200

    # Session token no longer valid
    me2 = await client.get("/api/auth/me", cookies={"session_token": token})
    assert me2.status_code == 401
```

- [ ] **Step 3: Run integration tests**

Run: `cd /home/swanster/projects/komik/backend && python -m pytest tests/test_integration.py -v`

Expected: All tests pass.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/lib/api.ts backend/tests/test_integration.py
git commit -m "feat: add auth API functions and integration test"
```

---

## Task 12: End-to-end smoke test

**Files:** (no new files)

**Interfaces:** (verification task)

- [ ] **Step 1: Start the full stack**

Run: `cd /home/swanster/projects/komik && docker-compose up -d suwayomi && cd backend && python run.sh &`

Wait for the server to be ready.

- [ ] **Step 2: Test the full flow**

Run:
```bash
# Register
curl -c /tmp/cookies.txt -X POST http://localhost:8000/api/auth/register \
  -H "Content-Type: application/json" -d '{"username":"smoke","password":"smoke123"}'

# Check login
curl -b /tmp/cookies.txt http://localhost:8000/api/auth/me

# Check library (should be empty)
curl -b /tmp/cookies.txt http://localhost:8000/api/library

# Logout
curl -b /tmp/cookies.txt -X POST http://localhost:8000/api/auth/logout

# Verify logged out
curl http://localhost:8000/api/auth/me
```

Expected: All commands return the expected responses.

- [ ] **Step 3: Commit**

```bash
git commit --allow-empty -m "chore: end-to-end smoke test passed"
```
