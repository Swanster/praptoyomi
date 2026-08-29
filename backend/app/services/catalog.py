from __future__ import annotations
import json

import httpx

from app.db.session import get_db


def map_content_warning(raw: str | None) -> str:
    """Keiyoushi's CONTENT_WARNING_* strings. Kept as-is here; Suwayomi uses
    a different enum (SAFE/MIXED/NSFW) consumed via the GraphQL API."""
    if not raw:
        return "CONTENT_WARNING_MIXED"
    if raw in ("CONTENT_WARNING_SAFE", "CONTENT_WARNING_MIXED", "CONTENT_WARNING_NSFW"):
        return raw
    return "CONTENT_WARNING_MIXED"


async def sync_keiyoushi_catalog(
    db_path: str, index_url: str, http: httpx.AsyncClient,
    suwayomi: "SuwayomiClient | None" = None,
) -> int:
    """Fetch the keiyoushi `index.json`, persist extensions and sources to the
    local SQLite, and — when a SuwayomiClient is provided — register the
    index as an extension store on the running Suwayomi instance.

    Registration is what makes /api/extensions/{pkg}/install work end-to-end.
    The Browse UI reads the local SQLite, so the catalog appears populated
    even before Suwayomi knows about the repo, but every Install click would
    otherwise hit Suwayomi with an unknown id and `updateExtension` would
    return `{extension: null}` (the symptom this fix targets).
    """
    r = await http.get(index_url)
    r.raise_for_status()
    body = r.json()

    extensions = (body.get("extensionList") or {}).get("extensions") or []

    async with get_db() as conn:
        for ext in extensions:
            pkg = ext.get("packageName")
            if not pkg:
                continue
            resources = ext.get("resources") or {}
            await conn.execute(
                """
                INSERT INTO keiyoushi_extensions
                  (package_name, name, content_warning, apk_url, jar_url, icon_url,
                   version_name, version_code, raw_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(package_name) DO UPDATE SET
                  name=excluded.name,
                  content_warning=excluded.content_warning,
                  apk_url=excluded.apk_url,
                  jar_url=excluded.jar_url,
                  icon_url=excluded.icon_url,
                  version_name=excluded.version_name,
                  version_code=excluded.version_code,
                  raw_json=excluded.raw_json,
                  updated_at=CURRENT_TIMESTAMP
                """,
                (
                    pkg,
                    ext.get("name", ""),
                    map_content_warning(ext.get("contentWarning")),
                    resources.get("apkUrl"),
                    resources.get("jarUrl"),
                    resources.get("iconUrl"),
                    ext.get("versionName"),
                    str(ext.get("versionCode", "")),
                    json.dumps(ext),
                ),
            )
            for src in ext.get("sources", []) or []:
                src_id = src.get("id")
                if not src_id:
                    continue
                await conn.execute(
                    """
                    INSERT INTO keiyoushi_sources
                      (id, package_name, name, language, home_url)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(package_name, id) DO UPDATE SET
                      name=excluded.name,
                      language=excluded.language,
                      home_url=excluded.home_url
                    """,
                    (
                        src_id,
                        pkg,
                        src.get("name", ""),
                        src.get("language", ""),
                        src.get("homeUrl"),
                    ),
                )
        await conn.commit()

    # Register the keiyoushi index as an extension store on Suwayomi so
    # subsequent /api/extensions/{pkg}/install calls resolve a real
    # extension id (otherwise Suwayomi returns `{extension: null}`).
    # addExtensionStore is idempotent on the upstream; safe on every sync.
    if suwayomi is not None:
        try:
            await suwayomi.add_extension_store(index_url)
            # Suwayomi does not auto-pull the list; force a fetch so the
            # next /api/extensions/{pkg}/install resolves a real id.
            await suwayomi.fetch_extensions()
        except Exception as e:
            # Don't fail a successful local sync because of a transient
            # upstream hiccup. Caller (router) still returns count; the
            # next /api/catalog/sync will retry the registration.
            import logging
            logging.getLogger(__name__).warning(
                "addExtensionStore/fetch failed for %s: %s", index_url, e
            )

    return len(extensions)
