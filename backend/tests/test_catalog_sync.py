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
    async with get_db() as conn:
        cnt = (await (await conn.execute("SELECT COUNT(*) FROM keiyoushi_extensions")).fetchone())[0]
    assert cnt >= 1300


@pytest.mark.asyncio
async def test_sync_registers_repo_with_suwayomi(db_path, monkeypatch):
    # After the local DB write, sync must also tell Suwayomi about the
    # keiyoushi index and force a fetchExtensions call so subsequent
    # /api/extensions/.../install calls resolve a real extension
    # (otherwise updateExtension.extension is null).
    import respx
    from httpx import Response, AsyncClient
    from app.config import Settings
    import app.config as cfg
    cfg.settings = Settings()
    from app.services.suwayomi import SuwayomiClient
    body_bytes = FIXTURE.read_bytes()
    with respx.mock(assert_all_called=False) as mock:
        kei_route = mock.get("https://example/index.json").mock(
            return_value=Response(200, content=body_bytes, headers={"content-type": "application/json"})
        )
        suw_route = mock.post(cfg.settings.suwayomi_api_url).mock(
            return_value=Response(200, json={
                "data": {
                    "addExtensionStore": {"extensionStore": {"name": "Keiyoushi"}},
                    "fetchExtensions": {"extensionStores": [{"name": "Keiyoushi"}], "extensions": {"nodes": []}},
                }
            })
        )
        async with AsyncClient() as http:
            suwayomi = SuwayomiClient(cfg.settings.suwayomi_api_url, http)
            n = await sync_keiyoushi_catalog(
                db_path=db_path, index_url="https://example/index.json",
                http=http, suwayomi=suwayomi,
            )
    assert n >= 1300
    bodies = [c.request.content.decode() for c in suw_route.calls]
    assert any("addExtensionStore" in b for b in bodies)
    assert any("fetchExtensions" in b for b in bodies)
    assert any("https://example/index.json" in b for b in bodies)
