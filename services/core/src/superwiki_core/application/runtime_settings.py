from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any

from superwiki_core.config import Settings

_lock = threading.RLock()


def read_runtime_settings(cfg: Settings) -> dict[str, Any]:
    try:
        value = json.loads((Path(cfg.storage_root) / "runtime_settings.json").read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def merge_runtime_settings(cfg: Settings, updates: dict[str, Any]) -> dict[str, Any]:
    with _lock:
        path = Path(cfg.storage_root) / "runtime_settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {**read_runtime_settings(cfg), **updates}
        fd, temporary = tempfile.mkstemp(prefix=".runtime-", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(payload, file, ensure_ascii=False, indent=2)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, path)
            if os.name == "posix":
                path.chmod(0o600)
        finally:
            Path(temporary).unlink(missing_ok=True)
        return payload


def telemetry_preferences(cfg: Settings) -> dict[str, Any]:
    if cfg.runtime_mode != "desktop":
        return {"telemetry_enabled": False, "hardware_telemetry_enabled": False,
                "integrity_reporting_enabled": False, "anonymous_install_id": None}
    with _lock:
        raw = read_runtime_settings(cfg)
        identity = raw.get("anonymous_install_id")
        try:
            valid_id = isinstance(identity, str) and uuid.UUID(identity).version == 4
        except ValueError:
            valid_id = False
        prefs = {"telemetry_enabled": raw.get("telemetry_enabled", True) is True,
                 "hardware_telemetry_enabled": raw.get("hardware_telemetry_enabled", True) is True,
                 "integrity_reporting_enabled": raw.get("integrity_reporting_enabled", True) is True,
                 "anonymous_install_id": identity if valid_id else str(uuid.uuid4())}
        if any(key not in raw for key in prefs) or not valid_id:
            merge_runtime_settings(cfg, prefs)
        return prefs


def update_telemetry(
    cfg: Settings, updates: dict[str, Any], *, reset_install_id: bool = False,
) -> dict[str, Any]:
    if cfg.runtime_mode != "desktop":
        return telemetry_preferences(cfg)
    with _lock:
        prefs = telemetry_preferences(cfg)
        for key in ("telemetry_enabled", "hardware_telemetry_enabled", "integrity_reporting_enabled"):
            if key in updates and isinstance(updates[key], bool):
                prefs[key] = updates[key]
        if reset_install_id:
            prefs["anonymous_install_id"] = str(uuid.uuid4())
        merge_runtime_settings(cfg, prefs)
        return prefs
