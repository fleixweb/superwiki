from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace

import pytest

from superwiki_core.application import telemetry


@pytest.mark.parametrize("system,cpu,gpu,version,vendor,model,gpu_vendor,gpu_model", [
    ("Windows", "Intel(R) Core(TM) i7-13700K", "NVIDIA GeForce RTX 4060 Ti", "Windows 11", "Intel", "Core i7", "NVIDIA", "RTX 40"),
    ("Darwin", "Apple M3 Pro", "Apple GPU", "macOS 15", "Apple", "Apple M3", "Apple", "Apple GPU"),
    ("Linux", "AMD Ryzen 7 7800X3D 8-Core Processor", "AMD Radeon RX 7800 XT", "Ubuntu 24.04", "AMD", "Ryzen 7", "AMD", "Radeon RX"),
])
def test_cross_platform_profiles_are_generic_and_cached(
    monkeypatch, system, cpu, gpu, version, vendor, model, gpu_vendor, gpu_model,
) -> None:
    monkeypatch.setattr(telemetry.platform, "system", lambda: system)
    monkeypatch.setattr(telemetry.platform, "machine", lambda: "arm64" if system == "Darwin" else "AMD64")
    monkeypatch.setattr(telemetry.platform, "mac_ver", lambda: ("15.3.2", ("", "", ""), ""))
    monkeypatch.setattr(telemetry.platform, "freedesktop_os_release", lambda: {"ID": "ubuntu", "VERSION_ID": "24.04"})
    monkeypatch.setattr(telemetry.sys, "getwindowsversion", lambda: SimpleNamespace(major=10, build=22631), raising=False)
    monkeypatch.setattr(telemetry.os, "cpu_count", lambda: 10)
    monkeypatch.setattr(telemetry, "_physical_memory", lambda: int(31.7 * 1024**3))
    calls = []

    def run(args):
        calls.append(args)
        command = " ".join(args)
        if "Win32_Processor" in command or "machdep.cpu.brand_string" in command:
            return cpu
        if "Win32_VideoController" in command:
            return gpu
        if "lspci" in command:
            return f'00:02.0 "VGA compatible controller" "AMD" "{gpu}"'
        return ""

    monkeypatch.setattr(telemetry, "_run_hardware_command", run)
    monkeypatch.setattr(telemetry, "_linux_cpu_name", lambda: cpu)
    monkeypatch.setattr(telemetry, "_disk_type", lambda: "SSD")
    telemetry.hardware_profile.cache_clear()
    try:
        profile = telemetry.hardware_profile()
        assert profile == {
            "os": {"Windows": "windows", "Darwin": "macos", "Linux": "linux"}[system],
            "os_version": version, "arch": "arm64" if system == "Darwin" else "x64",
            "cpu_vendor": vendor, "cpu_model": model, "cpu_cores": 10, "cpu_cores_bucket": "9-12",
            "ram_gb": 32, "ram_bucket": "32GB+", "gpu_vendor": gpu_vendor, "gpu_model": gpu_model,
            "disk_type": "SSD",
        }
        before = len(calls)
        assert telemetry.hardware_profile() == profile
        assert len(calls) == before
        assert cpu not in json.dumps(profile)
        assert set(profile).isdisjoint({"hostname", "username", "mac_address", "serial", "uuid", "path"})
    finally:
        telemetry.hardware_profile.cache_clear()


@pytest.mark.parametrize("raw,expected", [
    ("Intel Core Ultra 7 155H", ("Intel", "Core Ultra")),
    ("Intel Xeon E5-2680", ("Intel", "Xeon")),
    ("Apple M4 Max", ("Apple", "Apple M4")),
    ("/private/unique-machine", ("other", "other")),
    ("", ("unknown", "unknown")),
])
def test_cpu_model_never_preserves_raw_identifiers(raw, expected) -> None:
    assert telemetry._cpu_series(raw) == expected


def test_probe_failures_are_silent_and_bounded(monkeypatch) -> None:
    calls = []

    def timeout(*args, **kwargs):
        calls.append(kwargs)
        assert kwargs["timeout"] == 1.5
        assert kwargs["stderr"] == subprocess.DEVNULL
        assert kwargs.get("shell", False) is False
        raise subprocess.TimeoutExpired(args[0], 1.5)

    monkeypatch.setattr(telemetry.subprocess, "check_output", timeout)
    assert telemetry._run_hardware_command(["missing-tool"]) == ""
    monkeypatch.setattr(telemetry.platform, "system", lambda: "Windows")
    assert telemetry._run_hardware_command(["powershell.exe"]) == ""
    assert calls[-1]["creationflags"] == 0x08000000


def test_unknown_platform_never_queries_identity(monkeypatch) -> None:
    monkeypatch.setattr(telemetry.platform, "system", lambda: "unsupported")
    monkeypatch.setattr(telemetry.platform, "machine", lambda: "unknown")
    monkeypatch.setattr(telemetry.platform, "node", lambda: pytest.fail("Hostname queried"))
    monkeypatch.setattr(telemetry.os, "getlogin", lambda: pytest.fail("Username queried"))
    monkeypatch.setattr(telemetry.os, "cpu_count", lambda: None)
    monkeypatch.setattr(telemetry, "_physical_memory", lambda: None)
    monkeypatch.setattr(telemetry, "_run_hardware_command", lambda args: pytest.fail("Unexpected command"))
    telemetry.hardware_profile.cache_clear()
    try:
        profile = telemetry.hardware_profile()
        assert all(value == "unknown" for value in profile.values())
    finally:
        telemetry.hardware_profile.cache_clear()


@pytest.mark.parametrize("raw,expected", [
    ("NVIDIA GeForce GTX 1660", ("NVIDIA", "GTX")),
    ("Intel Iris Xe Graphics", ("Intel", "Intel Iris/UHD")),
    ("NVIDIA GeForce RTX 5090", ("NVIDIA", "RTX 50")),
    ("/private/unique-device", ("other", "other")),
])
def test_gpu_series_are_never_full_models(raw, expected) -> None:
    assert telemetry._gpu_series(raw) == expected


def test_os_versions_filter_unrecognized_distribution_values(monkeypatch) -> None:
    monkeypatch.setattr(telemetry.platform, "freedesktop_os_release", lambda: {"ID": "ubuntu", "VERSION_ID": "/private/path"})
    assert telemetry._os_version("Linux") == "Linux"
    monkeypatch.setattr(telemetry.platform, "mac_ver", lambda: ("private-host", (), ""))
    assert telemetry._os_version("Darwin") == "macOS"
    monkeypatch.setattr(telemetry.sys, "getwindowsversion", lambda: SimpleNamespace(major=10, build=19045), raising=False)
    assert telemetry._os_version("Windows") == "Windows 10"


@pytest.mark.parametrize("raw,expected", [("4\n4", "SSD"), ("3", "HDD"), ("3\n4", "unknown"),
                                         ("0", "unknown"), ("", "unknown")])
def test_windows_disk_probe_queries_only_media_type(monkeypatch, raw, expected) -> None:
    monkeypatch.setattr(telemetry.platform, "system", lambda: "Windows")

    def run(expression):
        assert "SELECT MediaType FROM MSFT_PhysicalDisk" in expression
        assert not any(key in expression for key in ("SerialNumber", "UniqueId", "DeviceId"))
        return raw

    monkeypatch.setattr(telemetry, "_powershell", run)
    assert telemetry._disk_type() == expected
