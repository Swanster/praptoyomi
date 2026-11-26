import pytest
import uuid

import pytest_asyncio
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.db.session import init_db

PASSWORD = "TestPass123!"


def _unique_username() -> str:
    return f"testuser_{uuid.uuid4().hex[:8]}"


@pytest_asyncio.fixture(autouse=True)
async def _setup_db(db_path):
    """Use the db_path fixture from conftest.py to set up a fresh test DB per test."""
    yield


@pytest.mark.asyncio
async def test_register_happy_path(db_path):
    """POST /api/auth/register — creates a user, returns 200 with ok/username, sets session_token cookie."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        username = _unique_username()
        r = await ac.post("/api/auth/register", json={"username": username, "password": PASSWORD})
        assert r.status_code == 200
        data = r.json()
        assert data.get("ok") is True
        assert data.get("username") == username
        assert "session_token" in r.cookies


@pytest.mark.asyncio
async def test_register_duplicate_username(db_path):
    """POST /api/auth/register — registering an existing username returns 409."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        username = _unique_username()
        await ac.post("/api/auth/register", json={"username": username, "password": PASSWORD})
        r = await ac.post("/api/auth/register", json={"username": username, "password": PASSWORD})
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "username_taken"


@pytest.mark.asyncio
async def test_login_happy_path(db_path):
    """POST /api/auth/login — valid credentials return 200 with token cookie (HttpOnly)."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        username = _unique_username()
        await ac.post("/api/auth/register", json={"username": username, "password": PASSWORD})
        r = await ac.post("/api/auth/login", json={"username": username, "password": PASSWORD})
        assert r.status_code == 200
        cookie_header = r.headers.get("set-cookie", "")
        assert "session_token" in cookie_header
        assert "HttpOnly" in cookie_header


@pytest.mark.asyncio
async def test_login_wrong_password(db_path):
    """POST /api/auth/login — wrong password returns 401."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        username = _unique_username()
        await ac.post("/api/auth/register", json={"username": username, "password": PASSWORD})
        r = await ac.post("/api/auth/login", json={"username": username, "password": "wrong"})
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "invalid_credentials"


@pytest.mark.asyncio
async def test_login_nonexistent_user(db_path):
    """POST /api/auth/login — nonexistent username returns 401."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.post("/api/auth/login", json={"username": _unique_username(), "password": PASSWORD})
        assert r.status_code == 401


@pytest.mark.asyncio
async def test_me_authenticated(db_path):
    """GET /api/auth/me — with valid session_token cookie returns 200 and user info."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        username = _unique_username()
        reg = await ac.post("/api/auth/register", json={"username": username, "password": PASSWORD})
        token = reg.cookies.get("session_token")
        r = await ac.get("/api/auth/me", headers={"Cookie": f"session_token={token}"})
        assert r.status_code == 200
        data = r.json()
        assert data["username"] == username
        assert data["id"] is not None


@pytest.mark.asyncio
async def test_me_unauthenticated(db_path):
    """GET /api/auth/me — without session_token cookie returns 401."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.get("/api/auth/me")
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "not_authenticated"


@pytest.mark.asyncio
async def test_logout_authenticated(db_path):
    """POST /api/auth/logout — clears the session_token cookie and returns 200."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        username = _unique_username()
        reg = await ac.post("/api/auth/register", json={"username": username, "password": PASSWORD})
        token = reg.cookies.get("session_token")
        r = await ac.post("/api/auth/logout", headers={"Cookie": f"session_token={token}"})
        assert r.status_code == 200
        # After logout, /me should be unauthenticated
        me = await ac.get("/api/auth/me", headers={"Cookie": f"session_token={token}"})
        assert me.status_code == 401


@pytest.mark.asyncio
async def test_protected_library_unauthenticated(db_path):
    """GET /api/library — returns 401 when no session_token cookie is present."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.get("/api/library")
        assert r.status_code == 401


@pytest.mark.asyncio
async def test_expired_session_same_utc_day_rejected(db_path):
    """Session expired earlier on the same UTC calendar day must return 401 and be purged on login."""
    import re
    from datetime import datetime, timedelta, timezone
    from app.db.session import get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        username = _unique_username()
        reg = await ac.post("/api/auth/register", json={"username": username, "password": PASSWORD})
        token = reg.cookies.get("session_token")
        async with get_db() as conn:
            cur = await conn.execute("SELECT expires_at FROM sessions WHERE token = ?", (token,))
            row = await cur.fetchone()
            assert row is not None
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", row["expires_at"])

            past_iso = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
            await conn.execute(
                "UPDATE sessions SET expires_at = ? WHERE token = ?",
                (past_iso, token),
            )
            await conn.commit()

        me = await ac.get("/api/auth/me", headers={"Cookie": f"session_token={token}"})
        assert me.status_code == 401
        lib = await ac.get("/api/library", headers={"Cookie": f"session_token={token}"})
        assert lib.status_code == 401

        login_resp = await ac.post("/api/auth/login", json={"username": username, "password": PASSWORD})
        assert login_resp.status_code == 200
        async with get_db() as conn:
            cur = await conn.execute("SELECT 1 FROM sessions WHERE token = ?", (token,))
            assert await cur.fetchone() is None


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
