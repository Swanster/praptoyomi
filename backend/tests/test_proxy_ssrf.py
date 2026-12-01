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


@pytest.mark.asyncio
@respx.mock
async def test_proxy_route_sets_private_cache_control(db_path, monkeypatch):
    import app.config as cfg
    from httpx import ASGITransport
    from app.main import app

    monkeypatch.setattr(cfg.settings, "proxy_allowed_hosts", ["cdn.example.com"])
    monkeypatch.setattr("app.services.proxy._resolve_host", lambda h: ["93.184.216.34"])
    respx.get("https://cdn.example.com/page.jpg").mock(
        return_value=Response(200, content=b"\xff\xd8\xff\xe0OK", headers={"content-type": "image/jpeg"})
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await ac.post("/api/auth/login", json={"username": "test", "password": "test1234"})
        r = await ac.get("/api/proxy/image", params={"url": "https://cdn.example.com/page.jpg"})
    assert r.status_code == 200
    assert r.headers["cache-control"] == "private, max-age=86400, immutable"
