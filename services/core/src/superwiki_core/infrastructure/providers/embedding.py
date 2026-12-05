from __future__ import annotations

import asyncio
import gc
import hashlib
import math
import os
import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

import httpx

from superwiki_core.application.telemetry import telemetry_operation


class EmbeddingProvider(Protocol):
    @property
    def dimensions(self) -> int:
        ...

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        ...


class DeterministicHashEmbeddingProvider:
    """Offline deterministic n-gram hash embedding for CI/tests without external API calls."""

    def __init__(self, dimensions: int = 32) -> None:
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        return self._dimensions

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self._dimensions
            lowered = text.lower().strip()
            # Character 2-grams + whitespace tokens give stable overlap for CN/EN queries
            grams = [lowered[i : i + 2] for i in range(max(len(lowered) - 1, 0))]
            grams.extend(lowered.split())
            if not grams:
                grams = ["_empty_"]
            for token in grams:
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "big") % self._dimensions
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


class OpenAICompatibleEmbeddingProvider:
    """Calls any OpenAI-compatible /v1/embeddings endpoint (OpenAI, Qwen, BGE, Ollama, etc.)."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        dimensions: int,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._dimensions = dimensions
        self._timeout = timeout_seconds

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @telemetry_operation("embedding_completed", "embedding")
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                f"{self._base_url}/embeddings",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self._model, "input": texts},
            )
            resp.raise_for_status()
            data = resp.json()["data"]
            data.sort(key=lambda item: item["index"])
            return [item["embedding"] for item in data]


class IdleReleasingLocalOnnxEmbeddingProvider:
    """Lazy-loaded local quantized ONNX embedding provider for low-spec desktop machines.

    - Uses lightweight multilingual INT8 ONNX model (default: intfloat/multilingual-e5-small, 384d, MIT)
      via optional Apache-2.0 `fastembed` runtime.
    - Supports configurable HuggingFace mirror endpoint (e.g. hf-mirror) for reliable download.
    - Automatically unloads model weights from RAM after `idle_ttl_seconds` of inactivity.
    """

    def __init__(
        self,
        *,
        model_name: str = "intfloat/multilingual-e5-small",
        dimensions: int = 384,
        cache_dir: str | None = None,
        hf_endpoint: str | None = None,
        idle_ttl_seconds: float = 180.0,
        loader: Callable[[], Any] | None = None,
    ) -> None:
        self._model_name = model_name
        self._dimensions = dimensions
        self._cache_dir = cache_dir
        self._hf_endpoint = hf_endpoint
        self._idle_ttl_seconds = idle_ttl_seconds
        self._custom_loader = loader
        self._model: Any | None = None
        self._last_used_monotonic: float = 0.0
        self._model_lock = threading.Lock()

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def _ensure_loaded(self) -> Any:
        with self._model_lock:
            if self._model is None:
                if self._custom_loader is not None:
                    self._model = self._custom_loader()
                else:
                    if self._hf_endpoint:
                        os.environ.setdefault("HF_ENDPOINT", self._hf_endpoint)
                    try:
                        from fastembed import TextEmbedding  # type: ignore[import-not-found]
                    except ImportError as exc:
                        raise RuntimeError(
                            "Local ONNX embedding requires optional dependency 'fastembed' (Apache-2.0)."
                        ) from exc
                    self._model = TextEmbedding(
                        model_name=self._model_name,
                        cache_dir=self._cache_dir,
                    )
            self._last_used_monotonic = time.monotonic()
            return self._model

    def release_if_idle(self, now: float | None = None) -> bool:
        """Unload model from memory if idle longer than `idle_ttl_seconds`."""
        # The idle sweep runs on the event loop; never wait for a model download.
        if not self._model_lock.acquire(blocking=False):
            return False
        try:
            if self._model is None:
                return False
            ts = now if now is not None else time.monotonic()
            if ts - self._last_used_monotonic >= self._idle_ttl_seconds:
                self._model = None
                gc.collect()
                return True
            return False
        finally:
            self._model_lock.release()

    def unload(self) -> None:
        with self._model_lock:
            if self._model is not None:
                self._model = None
                gc.collect()

    @telemetry_operation("embedding_completed", "embedding")
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        def _run_embed() -> list[list[float]]:
            model = self._ensure_loaded()
            raw_vecs = list(model.embed(texts))
            return [[float(x) for x in vec] for vec in raw_vecs]

        return await asyncio.to_thread(_run_embed)
