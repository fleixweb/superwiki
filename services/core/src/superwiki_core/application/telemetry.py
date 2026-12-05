# Copyright (c) 2026 Fleix
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
from __future__ import annotations

import asyncio
import ctypes
import functools
import math
import os
import platform
import subprocess
import time
import uuid
from collections import deque
from datetime import UTC, datetime
from typing import Any

import httpx

from superwiki_core import __version__
from superwiki_core.application.integrity import build_root, inspect_build
from superwiki_core.application.runtime_settings import telemetry_preferences
from superwiki_core.config import Settings, settings

EVENT_TYPES = frozenset({"app_started", "product_created", "document_imported", "document_parsed",
                         "embedding_completed", "search_performed", "mcp_connected", "core_error", "integrity_check"})
_ENUMS = {
    "file_type": {"pdf", "csv", "xlsx", "image", "other"},
    "file_size_bucket": {"<=1MB", "1-10MB", "10-50MB", "50MB+", "unknown"},
    "error_code": {"UNKNOWN", "INTERNAL_ERROR", "PARSE_FAILED", "JOB_NOT_FOUND", "ASSET_MISSING",
                   "ASSET_FILE_NOT_FOUND", "UNSUPPORTED_MEDIA_TYPE", "EMBEDDING_FAILED", "SEARCH_FAILED",
                   "AUTH_REQUIRED", "INVALID_FIELD_VALUE", "INTEGRITY_MODIFIED", "IMPORT_FAILED"},
    "component": {"core", "api", "mcp", "import", "embedding", "search", "integrity"},
    "build_type": {"official_release", "source_build", "custom_build"},
    "integrity_status": {"verified", "unsigned_source", "modified"},
    "mismatch_scope": {"manifest", "signature", "files", "unknown"},
}


def sanitized_properties(raw: dict[str, Any]) -> dict[str, Any]:
    result = {key: value for key, value in raw.items()
              if key in _ENUMS and isinstance(value, str) and value in _ENUMS[key]}
    if isinstance(raw.get("success"), bool):
        result["success"] = raw["success"]
    duration = raw.get("duration_ms")
    if isinstance(duration, (int, float)) and not isinstance(duration, bool) and math.isfinite(duration) and duration >= 0:
        result["duration_ms"] = min(round(duration), 86400000)
    return result


def file_size_bucket(size: int) -> str:
    return "<=1MB" if size <= 1024**2 else "1-10MB" if size <= 10 * 1024**2 else \
        "10-50MB" if size <= 50 * 1024**2 else "50MB+"


def _physical_memory() -> int | None:
    try:
        if os.name == "nt":
            class MemoryStatus(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                            *[(name, ctypes.c_ulonglong) for name in (
                                "total", "available", "page_total", "page_available", "virtual_total",
                                "virtual_available", "extended")]]
            value = MemoryStatus()
            value.length = ctypes.sizeof(value)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(value)):
                return int(value.total)
        elif platform.system() == "Darwin":
            return int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], timeout=1))
        else:
            return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        pass
    return None


def coarse_environment() -> dict[str, str]:
    system = {"Windows": "windows", "Darwin": "macos", "Linux": "linux"}.get(platform.system())
    machine = platform.machine().lower()
    arch = "arm64" if machine in {"arm64", "aarch64"} else "x64" if machine in {"amd64", "x86_64"} else None
    ram, cpu = _physical_memory(), os.cpu_count()
    # Preserve the wire labels: the upper buckets cover 5-8 and 9+ cores.
    result = {
        "ram_bucket": "unknown" if not ram else "<=8GB" if ram <= 8 * 1024**3 else "16GB" if ram <= 16 * 1024**3 else "32GB+",
        "cpu_cores_bucket": "unknown" if not cpu or cpu < 1 else "<=4" if cpu <= 4 else "6-8" if cpu <= 8 else "12+",
    }
    if system:
        result["os"] = system
    if arch:
        result["arch"] = arch
    return result


def update_parameters(cfg: Settings) -> dict[str, str]:
    if cfg.runtime_mode != "desktop":
        return {}
    prefs = telemetry_preferences(cfg)
    if not prefs["telemetry_enabled"]:
        return {}
    result = {"v": __version__, "mode": "desktop", "id": prefs["anonymous_install_id"], **coarse_environment()}
    if prefs["integrity_reporting_enabled"]:
        info = inspect_build(build_root(cfg))
        result.update({key: info[key] for key in ("build_type", "build_id", "integrity_status") if info[key]})
    return result


class TelemetryCollector:
    def __init__(self, cfg: Settings, *, client: httpx.AsyncClient | None = None) -> None:
        self.cfg, self.client = cfg, client
        self._queue: deque[dict[str, Any]] = deque(maxlen=250)
        self._task: asyncio.Task | None = None
        self._integrity_reported = False

    def record(self, event_type: str, properties: dict[str, Any] | None = None) -> None:
        if self.cfg.runtime_mode != "desktop" or not self.cfg.telemetry_events_url or event_type not in EVENT_TYPES:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._queue.append({"event_id": str(uuid.uuid4()), "event_type": event_type,
                            "event_time": datetime.now(UTC).isoformat(), "app_version": __version__,
                            "properties": sanitized_properties(properties or {})})
        if self._task is None or self._task.done():
            self._task = loop.create_task(self._drain())

    def clear(self) -> None:
        self._queue.clear()

    async def _drain(self) -> None:
        await asyncio.sleep(1)
        await self.flush()

    async def flush(self) -> None:
        if self.cfg.runtime_mode != "desktop" or not self._queue:
            return
        try:
            prefs = await asyncio.to_thread(telemetry_preferences, self.cfg)
            if not prefs["telemetry_enabled"]:
                self.clear()
                return
            info = await asyncio.to_thread(inspect_build, build_root(self.cfg)) if prefs["integrity_reporting_enabled"] else None
            while self._queue:
                batch = [self._queue.popleft() for _ in range(min(25, len(self._queue)))]
                if not prefs["integrity_reporting_enabled"]:
                    batch = [event for event in batch if event["event_type"] != "integrity_check"]
                    for event in batch:
                        for key in ("build_type", "integrity_status", "mismatch_scope"):
                            event["properties"].pop(key, None)
                elif info:
                    for event in batch:
                        event["build_type"] = info["build_type"]
                if not batch:
                    continue
                # Recheck immediately before each network write, including consent/ID changes.
                current = await asyncio.to_thread(telemetry_preferences, self.cfg)
                if current != prefs:
                    self.clear()
                    return
                payload = {"install_id": prefs["anonymous_install_id"], "events": batch}
                if self.client:
                    await self.client.post(self.cfg.telemetry_events_url, json=payload, timeout=4.0)
                else:
                    async with httpx.AsyncClient() as client:
                        await client.post(self.cfg.telemetry_events_url, json=payload, timeout=4.0)
        except (OSError, ValueError, httpx.HTTPError):
            self.clear()

    async def started(self, event_type: str = "app_started") -> None:
        if not self.cfg.telemetry_events_url:
            return
        self.record(event_type)
        if self.cfg.runtime_mode != "desktop" or self._integrity_reported:
            return
        try:
            prefs = await asyncio.to_thread(telemetry_preferences, self.cfg)
            if prefs["telemetry_enabled"] and prefs["integrity_reporting_enabled"]:
                info = await asyncio.to_thread(inspect_build, build_root(self.cfg))
                if info["build_type"] == "custom_build":
                    self.record("integrity_check", {key: info[key] for key in ("build_type", "integrity_status", "mismatch_scope")})
                    self._integrity_reported = True
        except (OSError, ValueError):
            pass

    async def close(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self.flush()


telemetry = TelemetryCollector(settings)


def telemetry_operation(event_type: str, component: str):
    def decorate(function):
        @functools.wraps(function)
        async def wrapped(*args, **kwargs):
            started = time.monotonic()
            try:
                result = await function(*args, **kwargs)
            except Exception:
                telemetry.record(event_type, {"success": False, "duration_ms": (time.monotonic() - started) * 1000})
                telemetry.record("core_error", {"error_code": "UNKNOWN", "component": component})
                raise
            telemetry.record(event_type, {"success": True, "duration_ms": (time.monotonic() - started) * 1000})
            return result
        return wrapped
    return decorate
