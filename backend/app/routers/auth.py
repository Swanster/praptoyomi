from __future__ import annotations
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import APIRouter, Request, Response

from app import config
from app.db.session import get_db
from app.errors import APIError
from app.schemas.auth import RegisterRequest, LoginRequest, UserOut, AuthResponse

router = APIRouter(prefix="/auth", tags=["auth"])


def _hash_password(password: str) -> str:
    # bcrypt only reads the first 72 bytes; truncate explicitly to keep the
    # silent-truncation behavior passlib provided before it was dropped.
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt()).decode("ascii")


def _verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], password_hash.encode("ascii"))
    except ValueError:
        return False


def _make_token() -> str:
    return secrets.token_hex(32)


def _expires_at() -> str:
    # Store as UTC YYYY-MM-DD HH:MM:SS to match SQLite datetime('now').
    return (datetime.now(timezone.utc) + timedelta(days=config.settings.session_ttl_days)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )


@router.post("/register")
async def register(
    body: RegisterRequest,
    response: Response,
) -> dict:
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT id FROM users WHERE username = ?", (body.username,)
        )
        if await cur.fetchone():
            raise APIError("username_taken", "Username already taken", status_code=409)
        password_hash = _hash_password(body.password)
        await conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (body.username, password_hash),
        )
        await conn.commit()
        cur = await conn.execute(
            "SELECT id, username, created_at FROM users WHERE username = ?",
            (body.username,),
        )
        row = await cur.fetchone()
        user = dict(row)
        token = _make_token()
        expires = _expires_at()
        await conn.execute(
            "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
            (token, user["id"], expires),
        )
        await conn.commit()
        response.set_cookie(
            key="session_token",
            value=token,
            httponly=True,
            samesite="Lax",
            path="/api",
            max_age=config.settings.session_ttl_days * 86400,
        )
        return AuthResponse(ok=True, username=user["username"]).model_dump()


@router.post("/login")
async def login(
    body: LoginRequest,
    response: Response,
) -> dict:
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (body.username,),
        )
        row = await cur.fetchone()
        if not row or not _verify_password(body.password, row["password_hash"]):
            raise APIError("invalid_credentials", "Invalid credentials", status_code=401)
        user = {"id": row["id"], "username": row["username"]}
        token = _make_token()
        expires = _expires_at()
        await conn.execute(
            "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
            (token, user["id"], expires),
        )
        await conn.execute(
            "DELETE FROM sessions WHERE datetime(expires_at) < datetime('now')"
        )
        await conn.commit()
        response.set_cookie(
            key="session_token",
            value=token,
            httponly=True,
            samesite="Lax",
            path="/api",
            max_age=config.settings.session_ttl_days * 86400,
        )
        return AuthResponse(ok=True, username=user["username"]).model_dump()


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
) -> dict:
    token = request.cookies.get("session_token")
    if token:
        async with get_db() as conn:
            await conn.execute(
                "DELETE FROM sessions WHERE token = ?", (token,)
            )
            await conn.commit()
    response.delete_cookie(key="session_token", path="/api")
    return {"ok": True}


@router.get("/me")
async def me(
    request: Request,
) -> dict:
    token = request.cookies.get("session_token")
    if not token:
        raise APIError("not_authenticated", "Not authenticated", status_code=401)
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT s.user_id, u.username, u.created_at "
            "FROM sessions s JOIN users u ON s.user_id = u.id "
            "WHERE s.token = ? AND datetime(s.expires_at) > datetime('now')",
            (token,),
        )
        row = await cur.fetchone()
    if not row:
        raise APIError("not_authenticated", "Not authenticated", status_code=401)
    return {"id": row["user_id"], "username": row["username"], "created_at": row["created_at"]}
