from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def load_script(name: str):
    path = Path(__file__).resolve().parents[3] / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_signed_manifest_roundtrip_and_tampering(tmp_path: Path, monkeypatch) -> None:
    from superwiki_core.application.integrity import inspect_build

    generator = load_script("generate_signing_keypair")
    private, public = generator.generate_keypair(tmp_path / "keys")
    assert isinstance(serialization.load_pem_private_key(private.read_bytes(), None), Ed25519PrivateKey)
    monkeypatch.setenv("SUPERWIKI_BUILD_SIGNING_PRIVATE_KEY", private.read_text())
    monkeypatch.setenv("SUPERWIKI_BUILD_PUBLIC_KEY_PEM", public.read_text())
    web = tmp_path / "apps/web/dist"
    core = tmp_path / "services/core/src/superwiki_core"
    (web / "assets").mkdir(parents=True)
    core.mkdir(parents=True)
    (web / "index.html").write_text("<h1>SuperWiki</h1>")
    (web / "assets/app.js").write_text("console.log('test')")
    (core / "__init__.py").write_text('__version__ = "0.1.0"')
    resources = {
        "services/core/src/superwiki_core/seed/default_fields.json": '[{"field_key":"test"}]',
        "services/core/seed/extra.json": "{}",
        "services/core/alembic.ini": "[alembic]\nscript_location = migrations\n",
        "services/core/migrations/env.py": "# migration environment\n",
        "services/core/migrations/versions/0001_initial.py": "# initial revision\n",
        "services/core/migrations/script.py.mako": "# revision template\n",
    }
    for relative, content in resources.items():
        file = tmp_path / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
    ignored = [
        core / "__pycache__/stale.py",
        core / "seed/stale.pyc",
        tmp_path / "services/core/migrations/__pycache__/stale.py",
        tmp_path / "services/core/migrations/stale.pyo",
        tmp_path / "services/core/seed/stale.pyc",
    ]
    for file in ignored:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"cache")
    signer = load_script("sign_build_manifest")
    stage = tmp_path / "released"
    manifest = signer.sign_build(tmp_path, git_commit="a" * 40, output_root=stage)
    assert resources.keys() <= manifest["files"].keys()
    for relative, content in resources.items():
        assert (stage / relative).read_text() == content
    assert not any((stage / file.relative_to(tmp_path)).exists() for file in ignored)
    assert inspect_build(stage)["build_type"] == "official_release"
    for relative, content in resources.items():
        file = stage / relative
        file.write_text("tampered")
        assert inspect_build(stage)["build_type"] == "custom_build", relative
        file.write_text(content)
    signer.sign_build(tmp_path, git_commit="a" * 40)
    verified = inspect_build(tmp_path)
    assert verified["build_type"] == "official_release"
    assert verified["integrity_status"] == "verified"
    assert len(verified["build_id"]) == 64
    (web / "assets/app.js").write_text("changed")
    assert inspect_build(tmp_path)["build_type"] == "custom_build"
    (web / "assets/app.js").write_text("console.log('test')")
    (core / "injected.py").write_text("pass")
    assert inspect_build(tmp_path)["mismatch_scope"] == "files"
    (core / "injected.py").unlink()
    (tmp_path / "build-manifest.sig").write_bytes(b"invalid")
    assert inspect_build(tmp_path)["mismatch_scope"] == "signature"
    (core / "seed/default_fields.json").unlink()
    with pytest.raises(ValueError, match="seeds and migrations"):
        signer.sign_build(tmp_path, git_commit="a" * 40)


def test_unsigned_and_incomplete_builds(tmp_path: Path) -> None:
    from superwiki_core.application.integrity import inspect_build

    assert inspect_build(tmp_path)["build_type"] == "source_build"
    (tmp_path / "build-manifest.json").write_text(json.dumps({"files": {"../escape": "abc"}}))
    assert inspect_build(tmp_path)["build_type"] == "custom_build"


def test_private_key_generation_refuses_overwrite(tmp_path: Path) -> None:
    generator = load_script("generate_signing_keypair")
    generator.generate_keypair(tmp_path)
    with pytest.raises(FileExistsError):
        generator.generate_keypair(tmp_path)


@pytest.mark.skipif(os.environ.get("RUN_PG_INTEGRATION") != "1", reason="Requires PG16 + pgvector")
def test_signed_runtime_starts_from_released_sources(tmp_path: Path, monkeypatch) -> None:
    generator = load_script("generate_signing_keypair")
    private, public = generator.generate_keypair(tmp_path / "keys")
    monkeypatch.setenv("SUPERWIKI_BUILD_SIGNING_PRIVATE_KEY", private.read_text())
    monkeypatch.setenv("SUPERWIKI_BUILD_PUBLIC_KEY_PEM", public.read_text())
    root = Path(__file__).resolve().parents[3]
    stage = tmp_path / "released"
    load_script("sign_build_manifest").sign_build(root, git_commit="0" * 40, output_root=stage)
    smoke = load_script("verify_signed_runtime")
    smoke.verify_released_startup(stage)
