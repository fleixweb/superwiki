from __future__ import annotations

import json
import stat
import uuid
from pathlib import Path

import httpx
import pytest

from superwiki_core.config import Settings


@pytest.mark.parametrize(
    ("cores", "expected"),
    [(None, "unknown"), (0, "unknown"), (1, "<=4"), (4, "<=4"),
     (5, "5-8"), (6, "5-8"), (8, "5-8"), (9, "9-12"),
     (10, "9-12"), (11, "9-12"), (12, "9-12"), (14, "unknown"), (16, "16+")],
)
def test_cpu_buckets_cover_all_positive_core_counts(
    monkeypatch: pytest.MonkeyPatch, cores: int | None, expected: str,
) -> None:
    from superwiki_core.application import telemetry

    monkeypatch.setattr(telemetry.os, "cpu_count", lambda: cores)
    monkeypatch.setattr(telemetry, "_physical_memory", lambda: None)
    assert telemetry.cpu_cores_bucket(cores) == expected


def test_telemetry_settings_persist_and_preserve_embedding(tmp_path: Path) -> None:
    from superwiki_core.application.runtime_settings import telemetry_preferences, update_telemetry
    from superwiki_core.infrastructure.providers.selector import update_embedding_settings

    cfg = Settings(storage_root=str(tmp_path), _env_file=None)
    first = telemetry_preferences(cfg)
    assert uuid.UUID(first["anonymous_install_id"]).version == 4
    assert first["telemetry_enabled"] is True
    assert first["hardware_telemetry_enabled"] is True
    update_telemetry(cfg, {"telemetry_enabled": False, "hardware_telemetry_enabled": False,
                           "integrity_reporting_enabled": False})
    update_embedding_settings({"embedding_mode": "none"}, cfg=cfg)
    same = telemetry_preferences(cfg)
    assert same["anonymous_install_id"] == first["anonymous_install_id"]
    assert same["telemetry_enabled"] is False
    assert same["hardware_telemetry_enabled"] is False
    new = update_telemetry(cfg, {}, reset_install_id=True)
    assert new["anonymous_install_id"] != first["anonymous_install_id"]
    payload = json.loads((tmp_path / "runtime_settings.json").read_text())
    assert payload["embedding_mode"] == "none"
    if __import__("os").name == "posix":
        assert stat.S_IMODE((tmp_path / "runtime_settings.json").stat().st_mode) == 0o600


def test_self_hosted_never_creates_identity_or_environment(tmp_path: Path, monkeypatch) -> None:
    from superwiki_core.application import telemetry
    from superwiki_core.application.runtime_settings import telemetry_preferences, update_telemetry
    from superwiki_core.application.telemetry import update_parameters

    cfg = Settings(storage_root=str(tmp_path), runtime_mode="self_hosted", _env_file=None)
    monkeypatch.setattr(telemetry, "hardware_profile", lambda: pytest.fail("Hosted mode collected hardware"))
    assert telemetry_preferences(cfg)["anonymous_install_id"] is None
    assert telemetry_preferences(cfg)["hardware_telemetry_enabled"] is False
    update_telemetry(cfg, {"telemetry_enabled": True}, reset_install_id=True)
    assert update_parameters(cfg) == {}
    assert not (tmp_path / "runtime_settings.json").exists()


def test_update_parameters_are_coarse_and_switches_control_payload(tmp_path: Path, monkeypatch) -> None:
    from superwiki_core.application import telemetry
    from superwiki_core.application.runtime_settings import update_telemetry
    from superwiki_core.application.telemetry import update_parameters

    cfg = Settings(storage_root=str(tmp_path), _env_file=None)
    profile = {"os": "linux", "arch": "x64", "os_version": "Ubuntu 24.04", "cpu_vendor": "Intel",
               "cpu_model": "Core i7", "cpu_cores": 10, "cpu_cores_bucket": "9-12", "ram_gb": 32,
               "ram_bucket": "32GB+", "gpu_vendor": "NVIDIA", "gpu_model": "RTX 40", "disk_type": "SSD"}
    monkeypatch.setattr(telemetry, "hardware_profile", lambda: profile)
    params = update_parameters(cfg)
    assert set(params) == {"v", "id", "mode", "build_type", "integrity_status", *profile}
    assert params["cpu_cores"] == "10"
    assert params["os"] in {"linux", "windows", "macos"}
    assert params["ram_bucket"] in {"<=8GB", "16GB", "32GB+", "unknown"}
    update_telemetry(cfg, {"integrity_reporting_enabled": False})
    assert "build_type" not in update_parameters(cfg)
    update_telemetry(cfg, {"hardware_telemetry_enabled": False})
    monkeypatch.setattr(telemetry, "hardware_profile", lambda: pytest.fail("Disabled hardware was collected"))
    assert set(update_parameters(cfg)) == {"v", "mode", "id"}
    update_telemetry(cfg, {"hardware_telemetry_enabled": True, "telemetry_enabled": False})
    assert update_parameters(cfg) == {}


def test_consent_revoked_during_first_probe_discards_prepared_parameters(tmp_path: Path, monkeypatch) -> None:
    from superwiki_core.application import telemetry
    from superwiki_core.application.runtime_settings import update_telemetry

    cfg = Settings(storage_root=str(tmp_path), _env_file=None)

    def profile():
        update_telemetry(cfg, {"hardware_telemetry_enabled": False})
        return {"os": "linux", "cpu_model": "Core i7"}

    monkeypatch.setattr(telemetry, "hardware_profile", profile)
    assert telemetry.update_parameters(cfg) == {}
    params = telemetry.update_parameters(cfg)
    assert set(params) == {"v", "mode", "id", "build_type", "integrity_status"}


@pytest.mark.asyncio
async def test_events_are_nonblocking_filtered_and_disabled_before_flush(tmp_path: Path) -> None:
    from superwiki_core.application.runtime_settings import update_telemetry
    from superwiki_core.application.telemetry import TelemetryCollector

    cfg = Settings(storage_root=str(tmp_path), _env_file=None)
    sent = []

    def receive(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(receive)) as client:
        collector = TelemetryCollector(cfg, client=client)
        collector.record("document_parsed", {"success": True, "duration_ms": 45, "file_type": "pdf",
                                             "file_path": "/private/document.pdf", "query": "secret",
                                             "error_code": "PRIVATE_BUSINESS_TEXT"})
        collector.record("not_allowed", {"secret": "secret"})
        await collector.flush()
        assert len(sent) == 1
        assert len(sent[0]["events"]) == 1
        assert sent[0]["events"][0]["properties"] == {"success": True, "duration_ms": 45, "file_type": "pdf"}
        assert "private" not in json.dumps(sent)
        collector.record("search_performed", {"success": True})
        update_telemetry(cfg, {"telemetry_enabled": False})
        await collector.flush()
        assert len(sent) == 1
        await collector.close()


@pytest.mark.asyncio
async def test_self_hosted_and_network_failure_do_not_affect_business(tmp_path: Path) -> None:
    from superwiki_core.application.telemetry import TelemetryCollector

    calls = []

    def fail(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise httpx.ConnectError("offline", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(fail)) as client:
        hosted = TelemetryCollector(Settings(runtime_mode="self_hosted", storage_root=str(tmp_path)), client=client)
        hosted.record("app_started")
        await hosted.flush()
        assert calls == []
        desktop = TelemetryCollector(Settings(storage_root=str(tmp_path)), client=client)
        desktop.record("app_started")
        await desktop.flush()
        assert len(calls) == 1
        await hosted.close()
        await desktop.close()


@pytest.mark.asyncio
async def test_worker_fallback_does_not_forward_identity_to_github(tmp_path: Path) -> None:
    from superwiki_core.application.updates import UpdateChecker

    requests = []

    def response(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.host == "superwiki.notedock.xyz":
            raise httpx.ConnectError("offline", request=request)
        return httpx.Response(200, json={"tag_name": "v0.2.0", "body": "[FORCE_UPDATE]"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(response)) as client:
        result = await UpdateChecker(client=client).check(Settings(storage_root=str(tmp_path)))
    assert result["has_update"] is True
    assert result["force_update"] is True
    assert requests[0].url.params["mode"] == "desktop"
    assert requests[1].url.host == "api.github.com"
    assert not requests[1].url.params


@pytest.mark.asyncio
@pytest.mark.parametrize("mode,enabled", [("desktop", False), ("self_hosted", True)])
async def test_update_requests_have_zero_telemetry_when_disabled(
    tmp_path: Path, mode: str, enabled: bool,
) -> None:
    from superwiki_core.application.runtime_settings import update_telemetry
    from superwiki_core.application.updates import UpdateChecker

    requests = []

    def response(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"tag_name": "0.1.0"})

    cfg = Settings(storage_root=str(tmp_path), runtime_mode=mode)
    update_telemetry(cfg, {"telemetry_enabled": enabled})
    async with httpx.AsyncClient(transport=httpx.MockTransport(response)) as client:
        await UpdateChecker(client=client).check(cfg)
    assert len(requests) == 1
    assert not requests[0].url.params


@pytest.mark.asyncio
@pytest.mark.parametrize("status,body", [(503, "offline"), (404, "<html>Not deployed</html>"), (200, "<html>challenge</html>")])
async def test_worker_unavailable_or_undeployed_falls_back(
    tmp_path: Path, status: int, body: str,
) -> None:
    from superwiki_core.application.updates import UpdateChecker

    calls = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.host == "superwiki.notedock.xyz":
            return httpx.Response(status, text=body)
        return httpx.Response(404, json={"message": "No release"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        result = await UpdateChecker(client=client).check(Settings(storage_root=str(tmp_path)))
    assert result["status"] == "no_release"
    assert len(calls) == 2
    assert not calls[1].url.params


@pytest.mark.asyncio
async def test_integrity_reporting_optout_and_bounded_batches(tmp_path: Path, monkeypatch) -> None:
    from superwiki_core.application import telemetry as module
    from superwiki_core.application.runtime_settings import update_telemetry

    cfg = Settings(storage_root=str(tmp_path))
    monkeypatch.setattr(module, "inspect_build", lambda root: {
        "build_type": "custom_build", "build_id": "a" * 64,
        "integrity_status": "modified", "mismatch_scope": "files",
    })
    sent = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: (sent.append(json.loads(request.content)) or httpx.Response(200))
    )) as client:
        collector = module.TelemetryCollector(cfg, client=client)
        await collector.started()
        await collector.started()
        await collector.flush()
        assert sum(event["event_type"] == "integrity_check" for body in sent for event in body["events"]) == 1
        sent.clear()
        update_telemetry(cfg, {"integrity_reporting_enabled": False})
        for _ in range(300):
            collector.record("search_performed", {"build_type": "custom_build", "success": True})
        await collector.flush()
        assert sum(len(body["events"]) for body in sent) == 250
        assert all(len(body["events"]) <= 25 for body in sent)
        assert "custom_build" not in json.dumps(sent)
        await collector.close()


def test_telemetry_api_auth_preferences_and_reset(tmp_path: Path, monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from superwiki_core.api.deps import require_admin_actor
    from superwiki_core.application.auth import ActorContext
    from superwiki_core.config import settings
    from superwiki_core.main import app

    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    client = TestClient(app)
    assert client.get("/api/v1/admin/settings/telemetry").status_code == 401
    app.dependency_overrides[require_admin_actor] = lambda: ActorContext(actor_type="admin")
    try:
        first = client.get("/api/v1/admin/settings/telemetry").json()
        assert first["telemetry_supported"] is True
        assert first["hardware_telemetry_enabled"] is True
        assert first["build_info"]["build_type"] == "source_build"
        changed = client.put("/api/v1/admin/settings/telemetry", json={
            "telemetry_enabled": False, "hardware_telemetry_enabled": False, "reset_install_id": True,
        }).json()
        assert changed["telemetry_enabled"] is False
        assert changed["hardware_telemetry_enabled"] is False
        assert changed["anonymous_install_id"] != first["anonymous_install_id"]
        monkeypatch.setattr(settings, "runtime_mode", "self_hosted")
        hosted = client.get("/api/v1/admin/settings/telemetry").json()
        assert hosted["telemetry_supported"] is False
        assert hosted["anonymous_install_id"] is None
        assert hosted["hardware_telemetry_enabled"] is False
    finally:
        app.dependency_overrides.pop(require_admin_actor, None)
