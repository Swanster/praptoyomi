from __future__ import annotations
from app.services.cache import TTLCacheWrapper
from app.services.sources import refresh_sources_cache


async def install_and_refresh(pkg_name, suwayomi, db_path: str, cache: TTLCacheWrapper) -> dict:
    res = await suwayomi.install_extension(pkg_name)
    cache.invalidate_prefix("sources")
    cache.invalidate_prefix("catalog")
    await refresh_sources_cache(db_path, suwayomi)
    return res


async def uninstall_and_refresh(pkg_name, suwayomi, db_path: str, cache: TTLCacheWrapper) -> dict:
    res = await suwayomi.uninstall_extension(pkg_name)
    cache.invalidate_prefix("sources")
    cache.invalidate_prefix("catalog")
    await refresh_sources_cache(db_path, suwayomi)
    return res
