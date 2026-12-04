from __future__ import annotations

import importlib.util
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from superwiki_core.config import Settings, settings
from superwiki_core.infrastructure.providers.embedding import (
    EmbeddingProvider,
    IdleReleasingLocalOnnxEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
)

_EMBEDDING_PERSIST_KEYS = (
    "embedding_mode",
    "embedding_api_base",
    "embedding_api_key",
    "embedding_model",
    "embedding_dimensions",
    "local_embedding_enabled",
    "local_embedding_model",
    "local_embedding_dimensions",
    "local_embedding_cache_dir",
    "local_embedding_hf_endpoint",
    "local_embedding_idle_ttl_seconds",
)


@dataclass(frozen=True)
class EmbeddingSelection:
    provider: EmbeddingProvider | None
    profile_key: str | None
    provider_name: str
    model_name: str | None
    dimensions: int | None


_NONE = EmbeddingSelection(None, None, "none", None, None)
_cached: EmbeddingSelection | None = None
_overrides_loaded = False


def _runtime_settings_path(cfg: Settings | None = None) -> Path:
    target_cfg = cfg or settings
    return Path(target_cfg.storage_root) / "runtime_settings.json"


def _mask_secret(secret: str | None) -> str | None:
    if not secret:
        return None
    if len(secret) <= 8:
        return "*" * len(secret)
    return f"{secret[:4]}****{secret[-4:]}"


def _load_persisted_embedding_overrides(cfg: Settings | None = None) -> None:
    global _overrides_loaded
    target_cfg = cfg or settings
    path = _runtime_settings_path(target_cfg)
    _overrides_loaded = True
    if not path.is_file():
        return
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if not isinstance(raw, dict):
        return
    for key in _EMBEDDING_PERSIST_KEYS:
        if key in raw:
            setattr(target_cfg, key, raw[key])


def reset_embedding_selection_cache() -> None:
    global _cached
    previous = _cached
    _cached = None
    if previous is not None and isinstance(previous.provider, IdleReleasingLocalOnnxEmbeddingProvider):
        previous.provider.unload()


def _cloud_selection(cfg: Settings) -> EmbeddingSelection | None:
    if not (cfg.embedding_api_base and cfg.embedding_api_key):
        return None
    provider = OpenAICompatibleEmbeddingProvider(
        base_url=cfg.embedding_api_base,
        api_key=cfg.embedding_api_key,
        model=cfg.embedding_model,
        dimensions=cfg.embedding_dimensions,
    )
    return EmbeddingSelection(
        provider=provider,
        profile_key=f"cloud:{cfg.embedding_model}:{cfg.embedding_dimensions}",
        provider_name="openai_compatible",
        model_name=cfg.embedding_model,
        dimensions=cfg.embedding_dimensions,
    )


def _local_selection(cfg: Settings) -> EmbeddingSelection:
    provider = IdleReleasingLocalOnnxEmbeddingProvider(
        model_name=cfg.local_embedding_model,
        dimensions=cfg.local_embedding_dimensions,
        cache_dir=cfg.local_embedding_cache_dir,
        hf_endpoint=cfg.local_embedding_hf_endpoint,
        idle_ttl_seconds=cfg.local_embedding_idle_ttl_seconds,
    )
    return EmbeddingSelection(
        provider=provider,
        profile_key=f"local_onnx:{cfg.local_embedding_model}:{cfg.local_embedding_dimensions}",
        provider_name="local_onnx",
        model_name=cfg.local_embedding_model,
        dimensions=cfg.local_embedding_dimensions,
    )


def resolve_embedding_selection(cfg: Settings | None = None) -> EmbeddingSelection:
    """Pick the embedding provider using the dual safeguard policy.

    auto: cloud API if configured -> local ONNX if enabled -> none (keyword + structured only).
    """
    cfg = cfg or settings
    mode = cfg.embedding_mode
    if mode == "none":
        return _NONE
    if mode == "cloud":
        return _cloud_selection(cfg) or _NONE
    if mode == "local_onnx":
        return _local_selection(cfg)

    cloud = _cloud_selection(cfg)
    if cloud is not None:
        return cloud
    if cfg.local_embedding_enabled:
        return _local_selection(cfg)
    return _NONE


def get_embedding_selection() -> EmbeddingSelection:
    """Process-wide cached selection so the local ONNX model is shared and idle-released once."""
    global _cached
    if not _overrides_loaded:
        _load_persisted_embedding_overrides(settings)
    if _cached is None:
        _cached = resolve_embedding_selection()
    return _cached


def release_idle_local_embedding() -> bool:
    sel = _cached
    if sel is not None and isinstance(sel.provider, IdleReleasingLocalOnnxEmbeddingProvider):
        return sel.provider.release_if_idle()
    return False


def get_embedding_settings_view(cfg: Settings | None = None) -> dict[str, Any]:
    target_cfg = cfg or settings
    if cfg is None and not _overrides_loaded:
        _load_persisted_embedding_overrides(target_cfg)
    sel = get_embedding_selection() if cfg is None else resolve_embedding_selection(target_cfg)
    local_loaded = isinstance(sel.provider, IdleReleasingLocalOnnxEmbeddingProvider) and sel.provider.is_loaded
    return {
        "embedding_mode": target_cfg.embedding_mode,
        "embedding_api_base": target_cfg.embedding_api_base,
        "has_embedding_api_key": bool(target_cfg.embedding_api_key),
        "embedding_api_key_masked": _mask_secret(target_cfg.embedding_api_key),
        "embedding_model": target_cfg.embedding_model,
        "embedding_dimensions": target_cfg.embedding_dimensions,
        "local_embedding_enabled": target_cfg.local_embedding_enabled,
        "local_embedding_model": target_cfg.local_embedding_model,
        "local_embedding_dimensions": target_cfg.local_embedding_dimensions,
        "local_embedding_cache_dir": target_cfg.local_embedding_cache_dir,
        "local_embedding_hf_endpoint": target_cfg.local_embedding_hf_endpoint,
        "local_embedding_idle_ttl_seconds": target_cfg.local_embedding_idle_ttl_seconds,
        "active_provider": sel.provider_name,
        "active_model": sel.model_name,
        "active_dimensions": sel.dimensions,
        "active_profile_key": sel.profile_key,
        "local_onnx_package_installed": importlib.util.find_spec("fastembed") is not None,
        "local_onnx_loaded": local_loaded,
    }


_OPTIONAL_STR_KEYS = {
    "embedding_api_base",
    "local_embedding_cache_dir",
    "local_embedding_hf_endpoint",
}


def update_embedding_settings(
    updates: dict[str, Any],
    *,
    clear_embedding_api_key: bool = False,
    cfg: Settings | None = None,
) -> dict[str, Any]:
    target_cfg = cfg or settings
    if cfg is None and not _overrides_loaded:
        _load_persisted_embedding_overrides(target_cfg)

    for key in _EMBEDDING_PERSIST_KEYS:
        if key == "embedding_api_key":
            if clear_embedding_api_key:
                target_cfg.embedding_api_key = None
            elif updates.get(key):
                target_cfg.embedding_api_key = str(updates[key]).strip()
            continue
        if key in updates:
            val = updates[key]
            if isinstance(val, str):
                stripped = val.strip()
                if key in _OPTIONAL_STR_KEYS:
                    val = stripped or None
                elif not stripped:
                    continue
                else:
                    val = stripped
            setattr(target_cfg, key, val)

    path = _runtime_settings_path(target_cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {key: getattr(target_cfg, key) for key in _EMBEDDING_PERSIST_KEYS}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if os.name == "posix":
        path.chmod(0o600)

    if cfg is None:
        reset_embedding_selection_cache()
    return get_embedding_settings_view(target_cfg)
