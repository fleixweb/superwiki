from __future__ import annotations

from dataclasses import dataclass

from superwiki_core.config import Settings, settings
from superwiki_core.infrastructure.providers.embedding import (
    EmbeddingProvider,
    IdleReleasingLocalOnnxEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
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
    if _cached is None:
        _cached = resolve_embedding_selection()
    return _cached


def release_idle_local_embedding() -> bool:
    sel = _cached
    if sel is not None and isinstance(sel.provider, IdleReleasingLocalOnnxEmbeddingProvider):
        return sel.provider.release_if_idle()
    return False
