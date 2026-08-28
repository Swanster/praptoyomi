from __future__ import annotations
from fastapi import APIRouter, Depends

from app import config
from app.deps import cache_dep, suwayomi_dep
from app.services.cache import TTLCacheWrapper
from app.services.suwayomi import SuwayomiClient
from app.services import extensions as ext_svc


router = APIRouter(prefix="/extensions", tags=["extensions"])


@router.post("/{package_name}/install")
async def install(
    package_name: str,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    return await ext_svc.install_and_refresh(package_name, suwayomi, config.settings.db_path, cache)


@router.post("/{package_name}/uninstall")
async def uninstall(
    package_name: str,
    cache: TTLCacheWrapper = Depends(cache_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    return await ext_svc.uninstall_and_refresh(package_name, suwayomi, config.settings.db_path, cache)


# Stub route: only exists so that an unsupported method on /toggle returns 405
# (method-not-allowed) rather than 404. PATCH on /toggle should never be wired
# up; the install/uninstall POSTs above are the supported toggle mechanism.
@router.get("/{package_name}/toggle")
async def toggle_status(package_name: str) -> dict:
    return {"ok": True, "package_name": package_name, "method": "unsupported"}
