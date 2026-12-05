"""Verify Rust extraction, signatures and real startup on a disposable PostgreSQL database."""
from __future__ import annotations

import asyncio
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from superwiki_core.application.integrity import inspect_build
from superwiki_core.config import Settings


async def _verify_released_startup(installed: Path) -> None:
    database_url = make_url(Settings().database_url)
    database = "superwiki_signed_smoke_" + uuid.uuid4().hex
    admin = create_async_engine(database_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    created = False
    try:
        async with admin.connect() as connection:
            version = int(await connection.scalar(text("SHOW server_version_num")))
            assert version // 10000 == 16, "Startup smoke requires PostgreSQL 16"
            await connection.execute(text(f'CREATE DATABASE "{database}"'))
            created = True
        await asyncio.to_thread(_smoke_released_core, installed,
                                database_url.set(database=database).render_as_string(hide_password=False))
    finally:
        try:
            if created:
                async with admin.connect() as connection:
                    await connection.execute(text(f'DROP DATABASE "{database}" WITH (FORCE)'))
        finally:
            await admin.dispose()


def _smoke_released_core(installed: Path, database_url: str) -> None:
    with tempfile.TemporaryDirectory(prefix="superwiki-released-startup-") as directory:
        temporary = Path(directory)
        core = installed / "services/core"
        token = secrets.token_urlsafe(24)
        env = {**os.environ, "PYTHONPATH": str(core / "src"), "PYTHONDONTWRITEBYTECODE": "1",
               "SUPERWIKI_DATABASE_URL": database_url, "SUPERWIKI_STORAGE_ROOT": str(temporary / "storage"),
               "SUPERWIKI_BUILD_ROOT": str(installed), "SUPERWIKI_LOCAL_ADMIN_TOKEN": token,
               "SUPERWIKI_RUNTIME_MODE": "desktop", "SUPERWIKI_EMBEDDING_MODE": "none",
               "SUPERWIKI_TELEMETRY_EVENTS_URL": "", "SUPERWIKI_UPDATE_CHECK_ENABLED": "false"}
        # Prove imports use the released sources, not an editable source checkout.
        subprocess.run([sys.executable, "-c", ("import pathlib, superwiki_core; "
                        "assert pathlib.Path(superwiki_core.__file__).resolve().is_relative_to("
                        "pathlib.Path('src').resolve())")], cwd=core, env=env, check=True)
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
                       cwd=core, env=env, check=True, timeout=60)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        with (temporary / "core.log").open("w+") as log:
            process = subprocess.Popen(
                [sys.executable, "-m", "superwiki_core.desktop_runner", "--port", str(port)],
                cwd=core, env=env, stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=2) as client:
                    deadline = time.monotonic() + 45
                    while time.monotonic() < deadline:
                        if process.poll() is not None:
                            raise AssertionError("Released core exited before becoming ready")
                        try:
                            ready = client.get("/readyz")
                            if ready.status_code == 200:
                                break
                        except httpx.TransportError:
                            pass
                        time.sleep(0.1)
                    else:
                        raise AssertionError("Released core readiness timed out")
                    assert ready.json()["status"] == "ready" and ready.json()["db"] == "connected"
                    fields = client.get("/api/v1/admin/fields", headers={"X-Local-Admin-Token": token})
                    assert fields.status_code == 200, fields.text
                    assert len(fields.json()) == 53, "Released core must load all 53 default fields"
                    build = client.get("/api/v1/admin/settings/telemetry", headers={"X-Local-Admin-Token": token})
                    assert build.status_code == 200, build.text
                    assert build.json()["build_info"]["build_type"] == "official_release"
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                log.seek(0)
                assert "FileNotFoundError" not in log.read(), "Released runtime has missing resources"


def verify_released_startup(installed: Path) -> None:
    asyncio.run(_verify_released_startup(installed))
    print("PASS: released sources, isolated PG16 migrations, /readyz, 53 default fields; temporary DB removed")


def verify() -> None:
    from sign_build_manifest import sign_build

    root = Path(__file__).resolve().parents[1]
    rust = root / "apps/desktop/src-tauri"
    key = Ed25519PrivateKey.generate()
    os.environ["SUPERWIKI_BUILD_SIGNING_PRIVATE_KEY"] = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    os.environ["SUPERWIKI_BUILD_PUBLIC_KEY_PEM"] = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    with tempfile.TemporaryDirectory(prefix="superwiki-signed-runtime-") as directory:
        temporary = Path(directory)
        stage = temporary / "stage"
        sign_build(root, git_commit="0" * 40, output_root=stage)
        cache = stage / "services/core/migrations/__pycache__"
        cache.mkdir()
        (cache / "ignored.py").write_bytes(b"not a runtime resource")
        (stage / "services/core/migrations/ignored.pyc").write_bytes(b"bytecode")
        # Stub only Tauri's metadata callback; use the actual production Rust generator.
        build_source = temporary / "build.rs"
        build_source.write_text('mod tauri_build { pub fn build() {} }\ninclude!(' +
                                json.dumps(str(rust / "build.rs")) + ');\n')
        executable_suffix = ".exe" if os.name == "nt" else ""
        generator = temporary / f"generator{executable_suffix}"
        subprocess.run(["rustc", "--edition=2021", str(build_source), "-o", str(generator)], check=True)
        for signed in (False, True):
            output = temporary / ("signed" if signed else "unsigned")
            output.mkdir()
            env = {**os.environ, "OUT_DIR": str(output)}
            env.pop("SUPERWIKI_SIGNED_RUNTIME_ROOT", None)
            if signed:
                env["SUPERWIKI_SIGNED_RUNTIME_ROOT"] = str(stage)
            subprocess.run([str(generator)], env=env, check=True, capture_output=True)
            source = temporary / "extract.rs"
            source.write_text('mod signed_runtime { include!(' +
                              json.dumps(str(rust / "src/signed_runtime.rs")) + '); }\n' +
                              'fn main() { let root = std::env::args().nth(1).unwrap(); ' +
                              'if let Some(path) = signed_runtime::materialize(std::path::Path::new(&root)).unwrap() ' +
                              '{ println!("{}", path.display()); } }\n')
            executable = output / f"extract{executable_suffix}"
            subprocess.run(["rustc", "--edition=2021", str(source), "-o", str(executable)], env=env, check=True)
            target = output / "app-data"
            result = subprocess.check_output([str(executable), str(target)], text=True).strip()
            if signed:
                installed = Path(result)
                assert inspect_build(installed)["build_type"] == "official_release"
                assert not (installed / "services/core/migrations/__pycache__").exists()
                assert not (installed / "services/core/migrations/ignored.pyc").exists()
                verify_released_startup(installed)
                for relative in ("services/core/src/superwiki_core/seed/default_fields.json",
                                 "services/core/migrations/env.py"):
                    resource = installed / relative
                    original = resource.read_bytes()
                    resource.write_bytes(original + b"modified")
                    assert inspect_build(installed)["build_type"] == "custom_build"
                    resource.write_bytes(original)
                file = installed / "apps/web/dist/index.html"
                file.write_bytes(file.read_bytes() + b"modified")
                subprocess.run([str(executable), str(target)], check=True, capture_output=True)
                assert inspect_build(installed)["build_type"] == "custom_build"
            else:
                assert not result
                assert not target.exists()
    print("PASS: unsigned build, signed Rust payload extraction, Ed25519 verification, tamper detection")


if __name__ == "__main__":
    verify()
