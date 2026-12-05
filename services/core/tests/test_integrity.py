from __future__ import annotations

import importlib.util
import json
from pathlib import Path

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
    signer = load_script("sign_build_manifest")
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


def test_unsigned_and_incomplete_builds(tmp_path: Path) -> None:
    from superwiki_core.application.integrity import inspect_build

    assert inspect_build(tmp_path)["build_type"] == "source_build"
    (tmp_path / "build-manifest.json").write_text(json.dumps({"files": {"../escape": "abc"}}))
    assert inspect_build(tmp_path)["build_type"] == "custom_build"


def test_private_key_generation_refuses_overwrite(tmp_path: Path) -> None:
    import pytest

    generator = load_script("generate_signing_keypair")
    generator.generate_keypair(tmp_path)
    with pytest.raises(FileExistsError):
        generator.generate_keypair(tmp_path)
