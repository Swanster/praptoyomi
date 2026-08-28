from __future__ import annotations
from app.db.session import get_db


def _is_nsfw(node: dict) -> bool:
    if node.get("isNsfw"):
        return True
    cw = node.get("contentWarning")
    if cw and cw != "SAFE":
        return True
    return False


async def refresh_sources_cache(db_path: str, suwayomi_client) -> int:
    data = await suwayomi_client.list_sources()
    nodes = (data.get("sources") or {}).get("nodes") or []
    installed_nodes = [n for n in nodes if (n.get("extension") or {}).get("isInstalled")]

    incoming_ids: set[str] = set()
    async with get_db() as conn:
        for node in installed_nodes:
            incoming_ids.add(node["id"])
            ext = node.get("extension") or {}
            await conn.execute(
                """
                INSERT INTO sources
                  (id, package_name, display_name, name, lang, icon_url, home_url, is_nsfw, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(id) DO UPDATE SET
                  package_name=excluded.package_name,
                  display_name=excluded.display_name,
                  name=excluded.name,
                  lang=excluded.lang,
                  icon_url=excluded.icon_url,
                  home_url=excluded.home_url,
                  is_nsfw=excluded.is_nsfw,
                  updated_at=CURRENT_TIMESTAMP
                """,
                (
                    node["id"],
                    ext.get("pkgName", ""),
                    node.get("displayName", ""),
                    node.get("name", ""),
                    node.get("lang", ""),
                    node.get("iconUrl"),
                    node.get("homeUrl"),
                    1 if _is_nsfw(node) else 0,
                ),
            )
        if incoming_ids:
            placeholders = ",".join("?" * len(incoming_ids))
            await conn.execute(
                f"DELETE FROM sources WHERE id NOT IN ({placeholders})",
                tuple(incoming_ids),
            )
        else:
            await conn.execute("DELETE FROM sources")
        await conn.commit()
    return len(incoming_ids)
