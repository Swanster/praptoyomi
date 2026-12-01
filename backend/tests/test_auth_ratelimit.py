from __future__ import annotations
from types import SimpleNamespace

import pytest
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.services.ratelimit import SlidingWindowLimiter, get_client_ip


def test_sliding_window_limiter_blocks_over_limit_and_recovers():
    now = [100.0]
    limiter = SlidingWindowLimiter(max_requests=3, window_seconds=10, clock=lambda: now[0])

    for _ in range(3):
        allowed, retry_after = limiter.check("1.2.3.4")
        assert allowed is True
        assert retry_after == 0

    allowed, retry_after = limiter.check("1.2.3.4")
    assert allowed is False
    assert retry_after >= 1

    # Different key is independent.
    assert limiter.check("5.6.7.8")[0] is True

    now[0] += 10.1
    assert limiter.check("1.2.3.4")[0] is True


def test_get_client_ip_ignores_forwarded_headers_unless_trusted():
    req = SimpleNamespace(
        headers={"cf-connecting-ip": "203.0.113.9", "x-forwarded-for": "198.51.100.2, 10.0.0.1"},
        client=SimpleNamespace(host="127.0.0.1"),
    )
    assert get_client_ip(req, trust_proxy_headers=False) == "127.0.0.1"
    assert get_client_ip(req, trust_proxy_headers=True) == "203.0.113.9"

    req_xff = SimpleNamespace(
        headers={"x-forwarded-for": "198.51.100.2, 203.0.113.50"},
        client=SimpleNamespace(host="127.0.0.1"),
    )
    assert get_client_ip(req_xff, trust_proxy_headers=True) == "203.0.113.50"


@pytest.mark.asyncio
async def test_login_rate_limit_ignores_spoofed_proxy_headers_when_untrusted(db_path):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        for i in range(10):
            r = await ac.post(
                "/api/auth/login",
                json={"username": "nobody", "password": "wrongpassword"},
                headers={
                    "CF-Connecting-IP": f"198.51.100.{i + 1}",
                    "X-Forwarded-For": f"198.51.100.{i + 1}",
                },
            )
            assert r.status_code == 401
        blocked = await ac.post(
            "/api/auth/login",
            json={"username": "nobody", "password": "wrongpassword"},
            headers={"CF-Connecting-IP": "198.51.100.99", "X-Forwarded-For": "198.51.100.99"},
        )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"


@pytest.mark.asyncio
async def test_login_rate_limited_after_10_attempts(db_path):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        for _ in range(10):
            r = await ac.post("/api/auth/login", json={"username": "nobody", "password": "wrongpassword"})
            assert r.status_code == 401
        blocked = await ac.post("/api/auth/login", json={"username": "nobody", "password": "wrongpassword"})
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"


@pytest.mark.asyncio
async def test_register_rate_limited_after_10_attempts(db_path, monkeypatch):
    import app.config as cfg
    monkeypatch.setattr(cfg.settings, "require_invite", True)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        for i in range(10):
            r = await ac.post(
                "/api/auth/register",
                json={"username": f"rl_user_{i}", "password": "Password123"},
            )
            assert r.status_code == 403
        blocked = await ac.post(
            "/api/auth/register",
            json={"username": "rl_user_11", "password": "Password123"},
        )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
