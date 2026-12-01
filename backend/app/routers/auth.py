from __future__ import annotations
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import APIRouter, Depends, Request, Response

from app import config
from app.db.session import get_db
from app.deps import (
    get_current_admin,
    get_current_user,
    login_limiter_dep,
    register_limiter_dep,
)
from app.errors import APIError
from app.services.ratelimit import SlidingWindowLimiter, get_client_ip
from app.schemas.auth import (
    AuthResponse,
    CreateInviteRequest,
    LoginRequest,
    RegisterRequest,
)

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


def _is_secure_cookie(request: Request) -> bool:
    if config.settings.cookie_secure is not None:
        return config.settings.cookie_secure
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return request.url.scheme == "https" or proto == "https"


async def _issue_session(conn, user_id: int, request: Request, response: Response) -> None:
    """Create a session row and attach the session_token cookie."""
    token = _make_token()
    expires = _expires_at()
    await conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
        (token, user_id, expires),
    )
    await conn.commit()
    response.set_cookie(
        key="session_token",
        value=token,
        httponly=True,
        secure=_is_secure_cookie(request),
        samesite="Lax",
        path="/api",
        max_age=config.settings.session_ttl_days * 86400,
    )


def _hash_invite_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


@router.get("/registration-info")
async def registration_info() -> dict:
    async with get_db() as conn:
        row = await (await conn.execute("SELECT COUNT(*) FROM users")).fetchone()
        user_count = row[0] if row else 0
    invite_required = bool(config.settings.invite_code) or (
        user_count > 0 and config.settings.require_invite
    )
    return {
        "allow_registration": bool(config.settings.allow_registration),
        "invite_required": invite_required,
    }


@router.post("/register")
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    limiter: SlidingWindowLimiter = Depends(register_limiter_dep),
) -> dict:
    if not config.settings.allow_registration:
        raise APIError("registration_disabled", "Registration is disabled", status_code=403)
    client_ip = get_client_ip(request, config.settings.trust_proxy_headers)
    allowed, _ = limiter.check(client_ip)
    if not allowed:
        raise APIError("rate_limited", "Too many requests, try again later", status_code=429)
    async with get_db() as conn:
        await conn.execute("BEGIN IMMEDIATE")
        try:
            cur = await conn.execute(
                "SELECT id FROM users WHERE username = ?", (body.username,)
            )
            if await cur.fetchone():
                raise APIError("username_taken", "Username already taken", status_code=409)
            count_row = await (await conn.execute("SELECT COUNT(*) FROM users")).fetchone()
            user_count = count_row[0] if count_row else 0
            is_first_user = user_count == 0

            must_check_invite = bool(config.settings.invite_code) or (
                not is_first_user and config.settings.require_invite
            )
            if must_check_invite:
                candidate = (body.invite_code or "").strip()
                static_ok = bool(config.settings.invite_code) and hmac.compare_digest(
                    candidate, config.settings.invite_code
                )
                if not static_ok:
                    if not candidate:
                        raise APIError(
                            "invalid_invite_code",
                            "Invalid or expired invite code",
                            status_code=403,
                        )
                    upd = await conn.execute(
                        "UPDATE invite_codes "
                        "SET uses_count = uses_count + 1 "
                        "WHERE code_hash = ? "
                        "  AND revoked_at IS NULL "
                        "  AND uses_count < max_uses "
                        "  AND (expires_at IS NULL OR datetime(expires_at) > datetime('now'))",
                        (_hash_invite_code(candidate),),
                    )
                    if upd.rowcount != 1:
                        raise APIError(
                            "invalid_invite_code",
                            "Invalid or expired invite code",
                            status_code=403,
                        )

            is_admin = 1 if is_first_user else 0
            password_hash = _hash_password(body.password)
            cur = await conn.execute(
                "INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, ?)",
                (body.username, password_hash, is_admin),
            )
            await _issue_session(conn, cur.lastrowid, request, response)
            return AuthResponse(
                ok=True,
                username=body.username,
                is_admin=bool(is_admin),
            ).model_dump()
        except Exception:
            await conn.rollback()
            raise


@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    limiter: SlidingWindowLimiter = Depends(login_limiter_dep),
) -> dict:
    client_ip = get_client_ip(request, config.settings.trust_proxy_headers)
    allowed, _ = limiter.check(client_ip)
    if not allowed:
        raise APIError("rate_limited", "Too many requests, try again later", status_code=429)
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT id, username, password_hash, is_admin FROM users WHERE username = ?",
            (body.username,),
        )
        row = await cur.fetchone()
        if not row or not _verify_password(body.password, row["password_hash"]):
            raise APIError("invalid_credentials", "Invalid credentials", status_code=401)
        await conn.execute(
            "DELETE FROM sessions WHERE datetime(expires_at) < datetime('now')"
        )
        await _issue_session(conn, row["id"], request, response)
        return AuthResponse(
            ok=True,
            username=row["username"],
            is_admin=bool(row["is_admin"]),
        ).model_dump()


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
    response.delete_cookie(
        key="session_token",
        path="/api",
        secure=_is_secure_cookie(request),
        samesite="Lax",
    )
    return {"ok": True}


@router.get("/me")
async def me(current_user: dict = Depends(get_current_user)) -> dict:
    return current_user


@router.get("/invites")
async def list_invites(current_admin: dict = Depends(get_current_admin)) -> list[dict]:
    async with get_db() as conn:
        cur = await conn.execute(
            "SELECT id, code_prefix, max_uses, uses_count, expires_at, revoked_at, created_at "
            "FROM invite_codes ORDER BY id DESC LIMIT 50"
        )
        rows = await cur.fetchall()
    return [dict(r) for r in rows]


@router.post("/invites", status_code=201)
async def create_invite(
    body: CreateInviteRequest,
    current_admin: dict = Depends(get_current_admin),
) -> dict:
    code = secrets.token_urlsafe(12)
    code_prefix = code[:6]
    expires_at = (
        (datetime.now(timezone.utc) + timedelta(hours=body.expires_in_hours)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        if body.expires_in_hours is not None
        else None
    )
    async with get_db() as conn:
        cur = await conn.execute(
            "INSERT INTO invite_codes (code_hash, code_prefix, created_by, max_uses, expires_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (_hash_invite_code(code), code_prefix, current_admin["id"], body.max_uses, expires_at),
        )
        invite_id = cur.lastrowid
        await conn.commit()
        row = await (
            await conn.execute(
                "SELECT id, code_prefix, max_uses, uses_count, expires_at, revoked_at, created_at "
                "FROM invite_codes WHERE id = ?",
                (invite_id,),
            )
        ).fetchone()
    return {**dict(row), "code": code}


@router.delete("/invites/{invite_id}")
async def revoke_invite(
    invite_id: int,
    current_admin: dict = Depends(get_current_admin),
) -> dict:
    async with get_db() as conn:
        cur = await conn.execute(
            "UPDATE invite_codes SET revoked_at = CURRENT_TIMESTAMP "
            "WHERE id = ? AND revoked_at IS NULL",
            (invite_id,),
        )
        await conn.commit()
    if cur.rowcount == 0:
        raise APIError("invite_not_found", "Invite not found or already revoked", status_code=404)
    return {"ok": True}
