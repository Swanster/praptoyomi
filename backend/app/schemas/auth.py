from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    invite_code: str | None = None


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    is_admin: bool = False
    created_at: str


class AuthResponse(BaseModel):
    ok: bool
    username: str
    is_admin: bool = False


class CreateInviteRequest(BaseModel):
    max_uses: int = Field(default=1, ge=1, le=100)
    expires_in_hours: int | None = Field(default=24, ge=1, le=24 * 365)
