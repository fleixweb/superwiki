# Copyright (c) 2026 Fleix
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
from __future__ import annotations

import asyncio
import ctypes
import functools
import math
import os
import platform
import re
import subprocess
import sys
import time
import uuid
from collections import deque
from datetime import UTC, datetime
from pathlib import Path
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


def _run_hardware_command(args: list[str]) -> str:
    try:
        options = {"creationflags": 0x08000000} if platform.system() == "Windows" else {}
        return subprocess.check_output(
            args, timeout=1.5, stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace", **options,
        ).strip()[:65536]
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


def _powershell(expression: str) -> str:
    return _run_hardware_command(["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
                                  "-Command", expression])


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
            return int(_run_hardware_command(["sysctl", "-n", "hw.memsize"]))
        else:
            return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        pass
    return None


def cpu_cores_bucket(cores: int | None) -> str:
    if not cores or cores < 1 or cores > 256:
        return "unknown"
    # Keep literal bucket boundaries honest; 13-15 cores still have an exact cpu_cores value.
    return "<=4" if cores <= 4 else "5-8" if cores <= 8 else "9-12" if cores <= 12 else "16+" if cores >= 16 else "unknown"


def _cpu_series(raw: str) -> tuple[str, str]:
    if not raw:
        return "unknown", "unknown"
    name = raw.replace("(R)", "").replace("(TM)", "")
    if "apple" in name.lower():
        match = re.search(r"\bM([1-9])\b", name, re.IGNORECASE)
        return "Apple", f"Apple M{match[1]}" if match else "other"
    if "intel" in name.lower():
        if re.search(r"\bCore\s+Ultra\b", name, re.IGNORECASE):
            return "Intel", "Core Ultra"
        match = re.search(r"\bCore\s+i([3579])\b", name, re.IGNORECASE)
        return "Intel", f"Core i{match[1]}" if match else "Xeon" if "xeon" in name.lower() else "other"
    if "amd" in name.lower() or "ryzen" in name.lower():
        match = re.search(r"\bRyzen\s+([3579])\b", name, re.IGNORECASE)
        return "AMD", f"Ryzen {match[1]}" if match else "other"
    return "other", "other"


def _gpu_series(raw: str) -> tuple[str, str]:
    if not raw:
        return "unknown", "unknown"
    if "apple" in raw.lower():
        return "Apple", "Apple GPU"
    if "nvidia" in raw.lower():
        match = re.search(r"\bRTX\s*(20|30|40|50)\d{2}\b", raw, re.IGNORECASE)
        return "NVIDIA", f"RTX {match[1]}" if match else "GTX" if "gtx" in raw.lower() else "other"
    if "amd" in raw.lower() or "radeon" in raw.lower():
        return "AMD", "Radeon RX" if re.search(r"\bRadeon\s+RX\b", raw, re.IGNORECASE) else "other"
    if "intel" in raw.lower():
        return "Intel", "Intel Iris/UHD" if re.search(r"iris|uhd", raw, re.IGNORECASE) else "Intel Integrated"
    return "other", "other"


def _linux_cpu_name() -> str:
    try:
        with Path("/proc/cpuinfo").open(encoding="utf-8") as file:
            for line in file:
                key, _, value = line.partition(":")
                if key.strip().lower() == "model name":
                    return value.strip()[:256]
    except OSError:
        pass
    return ""


def _os_version(system: str) -> str:
    try:
        if system == "Windows":
            version = sys.getwindowsversion()
            return "Windows 11" if version.build >= 22000 else "Windows 10" if version.major == 10 else "Windows"
        if system == "Darwin":
            major = platform.mac_ver()[0].split(".")[0]
            return f"macOS {major}" if re.fullmatch(r"[1-9]\d?", major) else "macOS"
        if system == "Linux":
            release = platform.freedesktop_os_release()
            version = release.get("VERSION_ID", "")
            distro = {"ubuntu": "Ubuntu", "debian": "Debian", "fedora": "Fedora"}.get(release.get("ID"))
            if distro and re.fullmatch(r"[1-9]\d?(?:\.\d{1,2})?", version):
                return f"{distro} {version}"
            return "Linux"
    except (OSError, ValueError, AttributeError):
        pass
    return "unknown"


def _disk_type() -> str:
    # Resolve only the system block device's rotational flag; virtual/ambiguous devices stay unknown.
    if platform.system() == "Windows":
        media = _powershell(
            "Get-CimInstance -Namespace root/Microsoft/Windows/Storage "
            "-Query 'SELECT MediaType FROM MSFT_PhysicalDisk' | Select-Object -ExpandProperty MediaType",
        ).splitlines()
        # No disk identifiers are queried. Only homogeneous physical media establish the system disk type.
        types = {line.strip() for line in media}
        return {frozenset({"4"}): "SSD", frozenset({"3"}): "HDD"}.get(frozenset(types), "unknown")
    if platform.system() == "Linux":
        try:
            if "microsoft" in platform.release().lower():
                return "unknown"
            identifier = os.stat("/").st_dev
            device = Path(f"/sys/dev/block/{os.major(identifier)}:{os.minor(identifier)}").resolve()
            if "virtual" in device.parts:
                return "unknown"
            if (device / "partition").exists():
                device = device.parent
            flag = (device / "queue/rotational").read_text().strip()
            return {"0": "SSD", "1": "HDD"}.get(flag, "unknown")
        except (OSError, ValueError):
            pass
    return "unknown"


@functools.lru_cache(maxsize=1)
def hardware_profile() -> dict[str, str | int]:
    system = platform.system()
    machine = platform.machine().lower()
    cpu, gpu = "", ""
    if system == "Windows":
        cpu = _powershell("Get-CimInstance -Query 'SELECT Name FROM Win32_Processor' | Select-Object -ExpandProperty Name")
        gpu = _powershell("Get-CimInstance -Query 'SELECT Name FROM Win32_VideoController' | Select-Object -ExpandProperty Name")
    elif system == "Darwin":
        cpu = _run_hardware_command(["sysctl", "-n", "machdep.cpu.brand_string"])
        if _cpu_series(cpu)[0] == "Apple":
            gpu = "Apple GPU"
    elif system == "Linux":
        cpu = _linux_cpu_name()
        display_lines = _run_hardware_command(["lspci", "-mm"]).splitlines()
        gpu = next((line for line in display_lines if re.search(r"VGA compatible controller|3D controller|Display controller", line)), "")
    ram, cores = _physical_memory(), os.cpu_count()
    ram_gb = max(1, round(ram / 1024**3)) if ram and ram > 0 else None
    if ram_gb and ram_gb > 1024:
        ram_gb = None
    cpu_vendor, cpu_model = _cpu_series(cpu)
    gpu_vendor, gpu_model = _gpu_series(gpu)
    return {
        "os": {"Windows": "windows", "Darwin": "macos", "Linux": "linux"}.get(system, "unknown"),
        "os_version": _os_version(system),
        "arch": "arm64" if machine in {"arm64", "aarch64"} else "x64" if machine in {"amd64", "x86_64"} else "unknown",
        "cpu_vendor": cpu_vendor, "cpu_model": cpu_model,
        "cpu_cores": cores if cores and 1 <= cores <= 256 else "unknown", "cpu_cores_bucket": cpu_cores_bucket(cores),
        "ram_gb": ram_gb or "unknown",
        "ram_bucket": "unknown" if not ram_gb else "<=8GB" if ram_gb <= 8 else "16GB" if ram_gb <= 16 else "32GB+",
        "gpu_vendor": gpu_vendor, "gpu_model": gpu_model, "disk_type": _disk_type(),
    }


def update_parameters(cfg: Settings) -> dict[str, str]:
    if cfg.runtime_mode != "desktop":
        return {}
    prefs = telemetry_preferences(cfg)
    if not prefs["telemetry_enabled"]:
        return {}
    result = {"v": __version__, "mode": "desktop", "id": prefs["anonymous_install_id"]}
    if prefs["hardware_telemetry_enabled"]:
        profile = hardware_profile()
        result.update({key: str(value) for key, value in profile.items()})
    if prefs["integrity_reporting_enabled"]:
        info = inspect_build(build_root(cfg))
        result.update({key: info[key] for key in ("build_type", "build_id", "integrity_status") if info[key]})
    # Consent or anonymous identity may change while hardware/file probes are running.
    return result if telemetry_preferences(cfg) == prefs else {}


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
