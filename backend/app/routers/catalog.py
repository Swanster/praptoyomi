from __future__ import annotations
from fastapi import APIRouter, Depends
import httpx

from app import config
from app.deps import get_current_admin, http_dep, suwayomi_dep
from app.services import catalog as cat
from app.services.suwayomi import SuwayomiClient
from app.db.session import get_db


router = APIRouter(
    prefix="/catalog",
    tags=["catalog"],
    dependencies=[Depends(get_current_admin)],
)
CATALOG_URL = "https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.json"


@router.post("/sync")
async def sync_catalog(
    http: httpx.AsyncClient = Depends(http_dep),
    suwayomi: SuwayomiClient = Depends(suwayomi_dep),
) -> dict:
    n = await cat.sync_keiyoushi_catalog(
        config.settings.db_path, CATALOG_URL, http, suwayomi=suwayomi
    )
    return {"synced": n}


@router.get("/browse")
async def browse(
    q: str | None = None,
    language: str | None = None,
    nsfw: bool = False,
) -> list[dict]:
    where, args = [], []
    if q:
        where.append("(ke.name LIKE ? OR ks.name LIKE ?)")
        args.extend([f"%{q}%", f"%{q}%"])
    if language:
        langs = [l.strip() for l in language.split(",")]
        placeholders = ",".join("?" * len(langs))
        where.append(f"ks.language IN ({placeholders})")
        args.extend(langs)
    if not nsfw:
        where.append("ke.content_warning != 'CONTENT_WARNING_NSFW'")
    sql = f"""
        SELECT ks.id, ks.package_name, ks.name, ks.language, ke.content_warning
        FROM keiyoushi_sources ks
        JOIN keiyoushi_extensions ke ON ke.package_name = ks.package_name
        WHERE NOT EXISTS (SELECT 1 FROM sources s WHERE s.id = ks.id)
        {' AND ' + ' AND '.join(where) if where else ''}
        ORDER BY ks.language, ks.name
        LIMIT 200
    """
    async with get_db() as conn:
        cur = await conn.execute(sql, args)
        rows = await cur.fetchall()
    return [dict(r) for r in rows]
