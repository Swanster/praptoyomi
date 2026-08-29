"""startup() must register the keiyoushi extension store on Suwayomi so
fresh deploys don't require a manual POST /api/catalog/sync before the
Browse -> Install path works.

Live: a startup failure must NOT crash boot; the next /api/catalog/sync
retries the registration. """
import os
import pytest
import pytest_asyncio
import respx
from httpx import Response, ASGITransport, AsyncClient

os.environ.setdefault("KOMIK_DB_PATH", ":memory:")
os.environ.setdefault("SUWAYOMI_API_URL", "http://suwayomi:4567/api/graphql")
os.environ.setdefault("SUWAYOMI_PAGE_BASE_URL", "http://suwayomi:4567")

import app.config as cfg  # noqa: E402
from app.config import Settings  # noqa: E402


@pytest_asyncio.fixture
async def _reset_state(monkeypatch, tmp_path):
    db = tmp_path / "test.db"
    monkeypatch.setenv("KOMIK_DB_PATH", str(db))
    cfg.settings = Settings()
    # Drop any singleton _http from a prior test so startup() rebuilds it.
    from app import deps
    deps._http = None
    deps._cache = None
    from app.db.session import init_db
    await init_db()
    yield
    from app import deps as _deps
    await _deps.shutdown()

@pytest.mark.asyncio
@respx.mock
async def test_startup_registers_keiyoushi_store(_reset_state):
    # Startup must register the keiyoushi store AND trigger a fetch so
    # Suwayomi has the extension list hot for the first install click.
    suw_route = respx.post(
        "http://suwayomi:4567/api/graphql"
    ).mock(return_value=Response(200, json={
        "data": {
            "addExtensionStore": {"extensionStore": {"name": "Keiyoushi"}},
            "fetchExtensions": {"extensionStores": [{"name": "Keiyoushi"}], "extensions": {"nodes": []}},
        }
    }))
    from app.deps import startup
    await startup()
    bodies = [c.request.content.decode() for c in suw_route.calls]
    assert any("addExtensionStore" in b for b in bodies)
    assert any("fetchExtensions" in b for b in bodies)
    assert any("raw.githubusercontent.com/keiyoushi/extensions/repo/index.json" in b for b in bodies)

@pytest.mark.asyncio
@respx.mock
async def test_startup_tolerates_suwayomi_failure(_reset_state):
    # If Suwayomi is down at boot, app must still come up; registration
    # will be retried on the next /api/catalog/sync.
    respx.post("http://suwayomi:4567/api/graphql").mock(
        side_effect=Exception("connection refused")
    )
    from app.deps import startup
    # Must not raise.
    await startup()
