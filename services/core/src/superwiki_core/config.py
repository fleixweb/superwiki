from __future__ import annotations

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SUPERWIKI_",
        env_file=".env",
        extra="ignore",
    )

    runtime_mode: Literal["desktop", "self_hosted"] = "desktop"
    database_url: str = "postgresql+asyncpg://superwiki:superwiki@127.0.0.1:5432/superwiki"
    storage_root: str = "./storage"
    local_admin_token: str | None = None
    sql_echo: bool = False


settings = Settings()
