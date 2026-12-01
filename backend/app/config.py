from __future__ import annotations
import json
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    db_path: str = Field(default="./data/komik.db", alias="KOMIK_DB_PATH")
    suwayomi_api_url: str = Field(
        default="http://suwayomi:4567/api/graphql", alias="SUWAYOMI_API_URL"
    )
    # Used by the chapter router to build the upstream page URL.
    # Defaults to the same host as the GraphQL endpoint with the port.
    suwayomi_page_base_url: str = Field(
        default="http://suwayomi:4567", alias="SUWAYOMI_PAGE_BASE_URL"
    )
    # NoDecode: take the raw .env string so the validators below can accept
    # both JSON lists (["a","b"]) and comma-separated values (a,b).
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )
    proxy_allowed_hosts: Annotated[list[str], NoDecode] = Field(default_factory=list)
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    session_ttl_days: int = Field(default=30, alias="KOMIK_SESSION_TTL_DAYS")
    allow_registration: bool = Field(default=True, alias="KOMIK_ALLOW_REGISTRATION")
    require_invite: bool = Field(default=True, alias="KOMIK_REQUIRE_INVITE")
    invite_code: str = Field(default="", alias="KOMIK_INVITE_CODE")
    cookie_secure: bool | None = Field(default=None, alias="KOMIK_COOKIE_SECURE")
    trust_proxy_headers: bool = Field(default=False, alias="KOMIK_TRUST_PROXY_HEADERS")

    @field_validator("cors_origins", "proxy_allowed_hosts", mode="before")
    @classmethod
    def _parse_str_list(cls, v: object) -> object:
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                return json.loads(v)
            return [item.strip() for item in v.split(",") if item.strip()]
        return v


settings = Settings()
