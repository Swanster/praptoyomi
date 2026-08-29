from __future__ import annotations
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    proxy_allowed_hosts: list[str] = Field(default_factory=list)
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    session_ttl_days: int = Field(default=30, alias="KOMIK_SESSION_TTL_DAYS")


settings = Settings()
