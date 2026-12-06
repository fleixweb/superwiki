from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from superwiki_core.config import Settings


@pytest.fixture(autouse=True)
def direct_github_for_release_unit_tests(monkeypatch):
    monkeypatch.setenv("SUPERWIKI_UPDATE_SERVICE_URL", "")


def release(version: str = "v0.2.0", body: str = "Improved product review.") -> dict[str, Any]:
    return {
        "tag_name": version,
        "name": "SuperWiki test release",
        "body": body,
        "html_url": "https://github.com/fleixweb/superwiki/releases/tag/v0.2.0",
        "published_at": "2026-12-01T12:00:00Z",
    }


def test_update_endpoint_requires_admin_auth() -> None:
    from superwiki_core.main import app

    assert TestClient(app).get("/api/v1/admin/updates/check").status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("mode,total,hardware", [
    ("desktop", True, True), ("desktop", True, False),
    ("desktop", False, True), ("self_hosted", True, True),
])
async def test_worker_hardware_consent_controls_actual_request(
    tmp_path: Path, monkeypatch, mode: str, total: bool, hardware: bool,
) -> None:
    from superwiki_core.application import telemetry
    from superwiki_core.application.runtime_settings import update_telemetry
    from superwiki_core.application.updates import UpdateChecker

    cfg = Settings(runtime_mode=mode, storage_root=str(tmp_path), _env_file=None,
                   update_service_url="https://superwiki.notedock.xyz/v1/apps/superwiki/check")
    update_telemetry(cfg, {"telemetry_enabled": total, "hardware_telemetry_enabled": hardware,
                           "integrity_reporting_enabled": False})
    allowed = mode == "desktop" and total and hardware

    def profile():
        assert allowed, "Hardware collected without consent"
        return {"cpu_model": "Core i7", "cpu_cores": 10, "cpu_cores_bucket": "9-12", "ram_gb": 32,
                "gpu_model": "RTX 40", "os_version": "Windows 11", "disk_type": "SSD"}

    monkeypatch.setattr(telemetry, "hardware_profile", profile)
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, json=release("v0.1.0"))

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        assert (await UpdateChecker(client=client).check(cfg))["status"] == "ok"
    params = dict(requests[0].url.params)
    if allowed:
        assert params["cpu_cores"] == "10" and params["cpu_cores_bucket"] == "9-12"
        assert params["gpu_model"] == "RTX 40"
    else:
        assert set(params) == ({"v", "mode", "id"} if mode == "desktop" and total else set())
    assert not {"hostname", "username", "mac", "serial", "path"}.intersection(params)


@pytest.mark.parametrize(
    ("latest", "current", "expected"),
    [
        ("v0.1.1", "0.1.0", True),
        ("v0.10.0", "v0.2.0", True),
        ("v0.1.0", "0.1.0", False),
        ("0.1.0+build.2", "0.1.0+build.1", False),
        ("0.1.0", "0.1.0-rc.1", True),
        ("0.1.0-rc.10", "0.1.0-rc.2", True),
        ("0.1.0-alpha.1", "0.1.0-alpha", True),
        ("0.1.0-alpha", "0.1.0-alpha.1", False),
        ("0.1.0-beta", "0.1.0-2", True),
        ("0.1.0-rc.1", "0.1.0", False),
        ("0.1.0", "0.2.0", False),
    ],
)
def test_semver_precedence(latest: str, current: str, expected: bool) -> None:
    from superwiki_core.application.updates import is_newer_version

    assert is_newer_version(latest, current) is expected


@pytest.mark.parametrize("version", ["latest", "1.0", "01.0.0", "1.0.0-01"])
def test_invalid_semver_is_rejected(version: str) -> None:
    from superwiki_core.application.updates import is_newer_version

    with pytest.raises(ValueError):
        is_newer_version(version, "0.1.0")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("body", "version", "force"),
    [
        ("Regular release", "v0.2.0", False),
        ("[FORCE_UPDATE]", "v0.2.0", True),
        ("<!-- force_update: true -->", "v0.2.0", True),
        ("<!-- min_required_version: 0.2.0 -->", "v0.2.0", True),
        ("<!-- min_required_version: 0.1.0 -->", "v0.2.0", False),
        ("<!-- min_required_version: invalid -->", "v0.2.0", False),
        ("<!-- force_update: false -->", "v0.2.0", False),
        ("[FORCE_UPDATE]", "v0.1.0", False),
        ("<!-- min_required_version: 0.2.0 -->", "v0.1.0", False),
    ],
)
async def test_update_policy(body: str, version: str, force: bool) -> None:
    from superwiki_core.application.updates import UpdateChecker

    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=release(version, body))
    )) as client:
        result = await UpdateChecker(client=client).check(Settings(_env_file=None))
    assert result["status"] == "ok"
    assert result["current_version"] == "0.1.0"
    assert result["latest_version"] == version
    assert result["has_update"] is (version != "v0.1.0")
    assert result["force_update"] is force
    assert result["release_notes"] == body
    assert result["release_name"] == "SuperWiki test release"
    assert result["published_at"] == "2026-12-01T12:00:00Z"


@pytest.mark.asyncio
@pytest.mark.parametrize(("code", "status"), [(404, "no_release"), (403, "unavailable"),
                                                 (429, "unavailable"), (502, "unavailable")])
async def test_github_errors_degrade_safely(code: int, status: str) -> None:
    from superwiki_core.application.updates import UpdateChecker

    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(code)
    )) as client:
        result = await UpdateChecker(client=client).check(Settings(_env_file=None))
    assert result["status"] == status
    assert result["current_version"] == "0.1.0"
    assert result["has_update"] is False
    assert result["force_update"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("error_type", [httpx.ReadTimeout, httpx.ConnectError])
async def test_network_errors_degrade_safely(error_type: type[httpx.RequestError]) -> None:
    from superwiki_core.application.updates import UpdateChecker

    def offline(request: httpx.Request) -> httpx.Response:
        raise error_type("offline", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(offline)) as client:
        result = await UpdateChecker(client=client).check(Settings(_env_file=None))
    assert result["status"] == "unavailable"
    assert result["has_update"] is False
    assert result["force_update"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [[], {"tag_name": "not-semver"}, {"tag_name": 2}, None])
async def test_malformed_release_never_triggers_gate(payload: Any) -> None:
    from superwiki_core.application.updates import UpdateChecker

    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=payload)
    )) as client:
        result = await UpdateChecker(client=client).check(Settings(_env_file=None))
    assert result["status"] == "unavailable"
    assert result["force_update"] is False


@pytest.mark.asyncio
async def test_cache_expiry_force_refresh_and_repository_isolation() -> None:
    from superwiki_core.application.updates import UpdateChecker

    calls: list[httpx.Request] = []
    now = 10.0

    def github(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=release())

    cfg = Settings(_env_file=None)
    async with httpx.AsyncClient(transport=httpx.MockTransport(github)) as client:
        checker = UpdateChecker(client=client, clock=lambda: now)
        first = await checker.check(cfg)
        assert await checker.check(cfg) == first
        assert len(calls) == 1
        await checker.check(cfg, force_refresh=True)
        assert len(calls) == 2
        now += 3601
        await checker.check(cfg)
        assert len(calls) == 3
        await checker.check(Settings(_env_file=None, github_repo="demo/fixture"))
        assert len(calls) == 4
    assert str(calls[0].url) == "https://api.github.com/repos/fleixweb/superwiki/releases/latest"
    assert calls[0].extensions["timeout"]["read"] == 4.0
    assert str(calls[-1].url) == "https://api.github.com/repos/demo/fixture/releases/latest"


@pytest.mark.asyncio
async def test_concurrent_checks_share_one_request() -> None:
    from superwiki_core.application.updates import UpdateChecker

    calls = 0

    async def github(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0)
        return httpx.Response(200, json=release())

    async with httpx.AsyncClient(transport=httpx.MockTransport(github)) as client:
        checker = UpdateChecker(client=client)
        results = await asyncio.gather(*(checker.check(Settings(_env_file=None)) for _ in range(5)))
    assert calls == 1
    assert all(result == results[0] for result in results)


@pytest.mark.asyncio
async def test_settings_disable_check_and_invalid_repository_avoids_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from superwiki_core.application.updates import UpdateChecker

    monkeypatch.setenv("SUPERWIKI_UPDATE_CHECK_ENABLED", "false")
    monkeypatch.setenv("SUPERWIKI_GITHUB_REPO", "demo/fixture")
    cfg = Settings(_env_file=None)
    assert cfg.github_repo == "demo/fixture"
    assert cfg.update_check_enabled is False
    result = await UpdateChecker().check(cfg)
    assert result["status"] == "disabled"
    assert result["force_update"] is False
    result = await UpdateChecker().check(Settings(
        _env_file=None, update_check_enabled=True, github_repo="../malformed/repo",
    ))
    assert result["status"] == "unavailable"


def test_update_endpoint_passes_force_refresh(monkeypatch: pytest.MonkeyPatch) -> None:
    from superwiki_core.api import admin
    from superwiki_core.api.deps import require_admin_actor
    from superwiki_core.application.auth import ActorContext
    from superwiki_core.main import app

    calls: list[bool] = []

    async def check(cfg: Settings, *, force_refresh: bool = False) -> dict[str, Any]:
        calls.append(force_refresh)
        return {"status": "no_release", "current_version": "0.1.0",
                "has_update": False, "force_update": False}

    monkeypatch.setattr(admin.update_checker, "check", check)
    app.dependency_overrides[require_admin_actor] = lambda: ActorContext(actor_type="admin")
    try:
        with TestClient(app) as client:
            assert client.get("/api/v1/admin/updates/check").json()["status"] == "no_release"
            assert client.get("/api/v1/admin/updates/check?force_refresh=true").status_code == 200
        assert calls == [False, True]
    finally:
        app.dependency_overrides.pop(require_admin_actor, None)
