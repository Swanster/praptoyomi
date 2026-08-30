from __future__ import annotations
from app.db.session import get_db


VALID_KEYS = {
    "theme", "nsfw_enabled",
    "reader_max_width_px", "reader_gap_px", "sources_lang_filter",
}


async def get_setting(key: str, user_id: int) -> str | None:
    if key not in VALID_KEYS:
        return None
    async with get_db() as conn:
        cur = await conn.execute("SELECT value FROM app_settings WHERE key=? AND user_id=?", (key, user_id))
        row = await cur.fetchone()
    return row[0] if row else None


async def set_setting(key: str, value: str, user_id: int) -> None:
    if key not in VALID_KEYS:
        raise ValueError(f"unknown setting: {key}")
    async with get_db() as conn:
        await conn.execute(
            """
            INSERT INTO app_settings (user_id, key, value, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id, key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP
            """,
            (user_id, key, value),
        )
        await conn.commit()


async def get_all_settings(user_id: int) -> dict[str, str]:
    async with get_db() as conn:
        rows = await (await conn.execute("SELECT key, value FROM app_settings WHERE user_id = ?", (user_id,))).fetchall()
    return {r["key"]: r["value"] for r in rows}
