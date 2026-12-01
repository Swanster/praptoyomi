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


@pytest.mark.asyncio
async def test_register_disabled_when_allow_registration_false(db_path, monkeypatch):
    import app.config as cfg
    monkeypatch.setattr(cfg.settings, "allow_registration", False)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.post("/api/auth/register", json={"username": _unique_username(), "password": PASSWORD})
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "registration_disabled"


@pytest.mark.asyncio
async def test_session_cookie_secure_on_https_forwarded_proto(db_path):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.post(
            "/api/auth/register",
            json={"username": _unique_username(), "password": PASSWORD},
            headers={"X-Forwarded-Proto": "https"},
        )
        assert r.status_code == 200
        assert "Secure" in r.headers.get("set-cookie", "")


@pytest.mark.asyncio
async def test_unauthenticated_catalog_sources_proxy_rejected(db_path):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        for method, path in [
            ("GET", "/api/catalog/browse"),
            ("POST", "/api/catalog/sync"),
            ("GET", "/api/sources/s1"),
            ("GET", "/api/sources/s1/popular"),
            ("GET", "/api/sources/s1/latest"),
            ("GET", "/api/sources/s1/search?q=solo"),
            ("GET", "/api/proxy/image?url=https://cdn.mangadex.org/a.jpg"),
        ]:
            resp = await ac.request(method, path)
            assert resp.status_code == 401, f"{method} {path} returned {resp.status_code}"


@pytest.mark.asyncio
async def test_first_user_is_admin_and_second_is_not(tmp_path, monkeypatch):
    from app.config import Settings
    import app.config as cfg
    from app.db.session import init_db
    from app.deps import startup, shutdown

    monkeypatch.setenv("KOMIK_DB_PATH", str(tmp_path / "fresh.db"))
    monkeypatch.delenv("KOMIK_REQUIRE_INVITE", raising=False)
    cfg.settings = Settings()
    await init_db()
    await startup()
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as first:
            info0 = (await first.get("/api/auth/registration-info")).json()
            assert info0 == {"allow_registration": True, "invite_required": False}

            r1 = await first.post("/api/auth/register", json={"username": "owner", "password": PASSWORD})
            assert r1.status_code == 200
            assert r1.json()["is_admin"] is True
            me1 = await first.get("/api/auth/me")
            assert me1.json()["is_admin"] is True

            info1 = (await first.get("/api/auth/registration-info")).json()
            assert info1 == {"allow_registration": True, "invite_required": True}

            inv_resp = await first.post("/api/auth/invites", json={"max_uses": 1, "expires_in_hours": 24})
            assert inv_resp.status_code == 201
            invite_code = inv_resp.json()["code"]

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as second:
            # Without invite code, second registration is blocked by default.
            blocked = await second.post("/api/auth/register", json={"username": "stranger", "password": PASSWORD})
            assert blocked.status_code == 403
            assert blocked.json()["error"]["code"] == "invalid_invite_code"

            r2 = await second.post(
                "/api/auth/register",
                json={"username": "friend", "password": PASSWORD, "invite_code": invite_code},
            )
            assert r2.status_code == 200
            assert r2.json()["is_admin"] is False
            me2 = await second.get("/api/auth/me")
            assert me2.json()["is_admin"] is False
            # Non-admin friend cannot access catalog or invite admin endpoints
            assert (await second.get("/api/catalog/browse")).status_code == 403
            assert (await second.post("/api/catalog/sync")).status_code == 403
            assert (await second.get("/api/auth/invites")).status_code == 403
            assert (await second.post("/api/auth/invites", json={"max_uses": 1})).status_code == 403

        # Reusing the 1-use invite code must fail.
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as third:
            reused = await third.post(
                "/api/auth/register",
                json={"username": "stranger2", "password": PASSWORD, "invite_code": invite_code},
            )
            assert reused.status_code == 403
            assert reused.json()["error"]["code"] == "invalid_invite_code"
    finally:
        await shutdown()


@pytest.mark.asyncio
async def test_invite_revoke_and_list(tmp_path, monkeypatch):
    from app.config import Settings
    import app.config as cfg
    from app.db.session import init_db
    from app.deps import startup, shutdown

    monkeypatch.setenv("KOMIK_DB_PATH", str(tmp_path / "revoke.db"))
    monkeypatch.delenv("KOMIK_REQUIRE_INVITE", raising=False)
    cfg.settings = Settings()
    await init_db()
    await startup()
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as admin:
            await admin.post("/api/auth/register", json={"username": "owner", "password": PASSWORD})
            created = (await admin.post("/api/auth/invites", json={"max_uses": 5, "expires_in_hours": 24})).json()
            listed = (await admin.get("/api/auth/invites")).json()
            assert len(listed) == 1
            assert "code" not in listed[0]
            assert listed[0]["code_prefix"] == created["code"][:6]

            rev = await admin.delete(f"/api/auth/invites/{created['id']}")
            assert rev.status_code == 200

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as friend:
            r = await friend.post(
                "/api/auth/register",
                json={"username": "late_friend", "password": PASSWORD, "invite_code": created["code"]},
            )
            assert r.status_code == 403
            assert r.json()["error"]["code"] == "invalid_invite_code"
    finally:
        await shutdown()


@pytest.mark.asyncio
async def test_invite_code_required_when_configured(db_path, monkeypatch):
    import app.config as cfg
    monkeypatch.setattr(cfg.settings, "invite_code", "rahasia-123")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        info = await ac.get("/api/auth/registration-info")
        assert info.status_code == 200
        assert info.json() == {"allow_registration": True, "invite_required": True}

        bad1 = await ac.post("/api/auth/register", json={"username": _unique_username(), "password": PASSWORD})
        assert bad1.status_code == 403
        assert bad1.json()["error"]["code"] == "invalid_invite_code"

        bad2 = await ac.post(
            "/api/auth/register",
            json={"username": _unique_username(), "password": PASSWORD, "invite_code": "wrong"},
        )
        assert bad2.status_code == 403

        ok = await ac.post(
            "/api/auth/register",
            json={"username": _unique_username(), "password": PASSWORD, "invite_code": "rahasia-123"},
        )
        assert ok.status_code == 200


@pytest.mark.asyncio
async def test_legacy_users_table_migration_adds_is_admin(tmp_path, monkeypatch):
    import aiosqlite
    from app.config import Settings
    import app.config as cfg
    from app.db.session import init_db, get_db

    legacy_db = tmp_path / "legacy.db"
    async with aiosqlite.connect(legacy_db) as conn:
        await conn.execute(
            "CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
        await conn.execute("INSERT INTO users (id, username, password_hash) VALUES (1, 'owner', 'hash')")
        await conn.commit()

    monkeypatch.setenv("KOMIK_DB_PATH", str(legacy_db))
    cfg.settings = Settings()
    await init_db()
    async with get_db() as conn:
        row = await (await conn.execute("SELECT is_admin FROM users WHERE id = 1")).fetchone()
        assert row["is_admin"] == 1


@pytest.mark.asyncio
async def test_concurrent_first_user_registration_grants_only_one_admin(tmp_path, monkeypatch):
    import asyncio
    from app.config import Settings
    import app.config as cfg
    from app.db.session import init_db, get_db
    from app.deps import startup, shutdown

    monkeypatch.setenv("KOMIK_DB_PATH", str(tmp_path / "race.db"))
    monkeypatch.delenv("KOMIK_REQUIRE_INVITE", raising=False)
    cfg.settings = Settings()
    await init_db()
    await startup()
    try:
        # Both requests enter register() before either commits; await asyncio.sleep
        # inside _hash_password ensures overlap at the check/insert window if not serialized.
        import app.routers.auth as auth_router
        orig_hash = auth_router._hash_password

        def slow_hash(pw: str) -> str:
            import time
            time.sleep(0.05)
            return orig_hash(pw)

        monkeypatch.setattr(auth_router, "_hash_password", slow_hash)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c1, \
                   AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c2:
            r1, r2 = await asyncio.gather(
                c1.post("/api/auth/register", json={"username": "race1", "password": PASSWORD}),
                c2.post("/api/auth/register", json={"username": "race2", "password": PASSWORD}),
            )
        statuses = sorted([r1.status_code, r2.status_code])
        assert statuses == [200, 403]
        async with get_db() as conn:
            row = await (await conn.execute("SELECT COUNT(*) FROM users WHERE is_admin = 1")).fetchone()
            assert row[0] == 1
    finally:
        await shutdown()


@pytest.mark.asyncio
async def test_register_rejects_short_password_under_8_chars(db_path):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.post("/api/auth/register", json={"username": _unique_username(), "password": "short77"})
        assert r.status_code == 422
