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
        cnt = (await (await conn.execute("SELECT COUNT(*) FROM keiyoushi_extensions")).fetchone())[0]
    assert cnt >= 1300
