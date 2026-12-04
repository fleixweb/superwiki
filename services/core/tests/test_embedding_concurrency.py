from __future__ import annotations

import asyncio
import threading

import pytest

from superwiki_core.api import admin
from superwiki_core.application.auth import ActorContext
from superwiki_core.config import settings
from superwiki_core.infrastructure.providers import selector
from superwiki_core.infrastructure.providers.embedding import (
    IdleReleasingLocalOnnxEmbeddingProvider,
)


@pytest.mark.asyncio
async def test_embedding_settings_remain_responsive_while_retiring_loading_model(tmp_path, monkeypatch):
    load_started = threading.Event()
    unload_started = threading.Event()
    allow_load = threading.Event()
    fallback_fired = threading.Event()

    def loader():
        load_started.set()
        allow_load.wait(timeout=5)
        return object()

    def fallback():
        fallback_fired.set()
        allow_load.set()

    provider = IdleReleasingLocalOnnxEmbeddingProvider(loader=loader)
    original_unload = provider.unload

    def unload():
        unload_started.set()
        original_unload()

    monkeypatch.setattr(provider, "unload", unload)
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    monkeypatch.setattr(settings, "embedding_mode", "local_onnx")
    monkeypatch.setattr(selector, "_overrides_loaded", True)
    monkeypatch.setattr(
        selector, "_cached", selector.EmbeddingSelection(provider, "test", "local_onnx", "test", 384)
    )
    loading_thread = threading.Thread(target=provider._ensure_loaded)
    loading_thread.start()
    timer = threading.Timer(3, fallback)
    update = None
    try:
        assert await asyncio.to_thread(load_started.wait, 3)
        timer.start()
        update = asyncio.create_task(
            admin.put_embedding_settings(
                admin.EmbeddingSettingsUpdatePayload(embedding_mode="none"),
                ActorContext(actor_type="admin"),
            )
        )
        assert await asyncio.to_thread(unload_started.wait, 2)
        responsive = not fallback_fired.is_set()
        current_selection = selector.get_embedding_selection()
        allow_load.set()
        result = await update
        assert responsive
        assert result["active_provider"] == "none"
        assert current_selection.provider is None
        assert selector.get_embedding_selection() is current_selection
        assert not provider.is_loaded
    finally:
        allow_load.set()
        timer.cancel()
        await asyncio.to_thread(loading_thread.join, 3)
        if update is not None:
            await update


def test_idle_release_does_not_wait_for_model_loading():
    load_started = threading.Event()
    allow_load = threading.Event()
    release_finished = threading.Event()
    released = []

    def loader():
        load_started.set()
        allow_load.wait(timeout=5)
        return object()

    provider = IdleReleasingLocalOnnxEmbeddingProvider(loader=loader)

    def release():
        released.append(provider.release_if_idle())
        release_finished.set()

    loading_thread = threading.Thread(target=provider._ensure_loaded)
    release_thread = threading.Thread(target=release)
    loading_thread.start()
    try:
        assert load_started.wait(timeout=3)
        release_thread.start()
        finished_while_loading = release_finished.wait(timeout=0.5)
    finally:
        allow_load.set()
        loading_thread.join(timeout=3)
        if release_thread.ident is not None:
            release_thread.join(timeout=3)
    assert finished_while_loading
    assert released == [False]
    assert provider.is_loaded


@pytest.mark.asyncio
async def test_concurrent_first_embedding_loads_model_once_and_can_reload():
    first_load_started = threading.Event()
    another_load_started = threading.Event()
    allow_load = threading.Event()
    loads = []

    class Model:
        def embed(self, texts):
            return [[0.5] * 4 for _ in texts]

    def loader():
        loads.append(1)
        if len(loads) == 1:
            first_load_started.set()
        else:
            another_load_started.set()
        assert allow_load.wait(timeout=5)
        return Model()

    provider = IdleReleasingLocalOnnxEmbeddingProvider(dimensions=4, loader=loader)
    first = asyncio.create_task(provider.embed_texts(["first"]))
    try:
        assert await asyncio.to_thread(first_load_started.wait, 3)
        second = asyncio.create_task(provider.embed_texts(["second"]))
        try:
            await asyncio.to_thread(another_load_started.wait, 0.2)
        finally:
            allow_load.set()
        assert await first == [[0.5] * 4]
        assert await second == [[0.5] * 4]
        assert len(loads) == 1
        provider.unload()
        assert not provider.is_loaded
        assert await provider.embed_texts(["reload"]) == [[0.5] * 4]
        assert len(loads) == 2
    finally:
        allow_load.set()
        await first
