from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_storage_root(config_file: Path | None = None) -> Path:
    parents = (config_file or Path(__file__)).resolve().parents
    if len(parents) > 4 and (parents[4] / "services" / "core").is_dir():
        return parents[4] / "storage"
    return Path.home() / ".superwiki" / "storage"


DEFAULT_STORAGE_ROOT = _default_storage_root()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SUPERWIKI_",
        env_file=".env",
        extra="ignore",
    )

    runtime_mode: Literal["desktop", "self_hosted"] = "desktop"
    database_url: str = "postgresql+asyncpg://superwiki:superwiki@127.0.0.1:5432/superwiki"
    storage_root: str = str(DEFAULT_STORAGE_ROOT)
    local_admin_token: str | None = None
    sql_echo: bool = False
    github_repo: str = "fleixweb/superwiki"
    update_check_enabled: bool = True
    update_service_url: str | None = "https://superwiki.notedock.xyz/v1/apps/superwiki/check"
    telemetry_events_url: str | None = "https://superwiki.notedock.xyz/v1/apps/superwiki/events"
    build_root: str | None = None

    # Embedding dual safeguard:
    # 1) cloud OpenAI-compatible API (optional, high precision, vendor-neutral)
    # 2) local quantized ONNX (offline, zero cost, idle auto-release for low-spec PCs)
    # 3) none -> structured + jieba full-text + model substring only
    embedding_mode: Literal["auto", "cloud", "local_onnx", "none"] = "auto"
    embedding_api_base: str | None = None
    embedding_api_key: str | None = None
    embedding_model: str = "BAAI/bge-m3"
    embedding_dimensions: int = 1024
    local_embedding_enabled: bool = False
    local_embedding_model: str = "intfloat/multilingual-e5-small"
    local_embedding_dimensions: int = 384
    local_embedding_cache_dir: str | None = None
    local_embedding_hf_endpoint: str | None = None
    local_embedding_idle_ttl_seconds: float = 180.0


settings = Settings()
