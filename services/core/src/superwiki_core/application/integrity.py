# Copyright (c) 2026 Fleix
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from superwiki_core import __version__
from superwiki_core.config import Settings

# Official release trust anchor. Never put a private key here.
OFFICIAL_BUILD_PUBLIC_KEY_PEM = """-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEAyrS0UUBwPUlOk3RSnnMZSnXz3OjUbd3sOF7MbARAyXg=
-----END PUBLIC KEY-----
"""


def build_root(cfg: Settings) -> Path:
    if cfg.build_root:
        return Path(cfg.build_root).resolve()
    parents = Path(__file__).resolve().parents
    if len(parents) > 5 and (parents[5] / "services/core").is_dir():
        return parents[5]
    return Path(__file__).resolve().parents[1]


def inspect_build(root: Path) -> dict[str, Any]:
    result: dict[str, Any] = {"build_type": "source_build", "build_id": None,
                              "integrity_status": "unsigned_source", "mismatch_scope": None}
    manifest_file, signature_file = root / "build-manifest.json", root / "build-manifest.sig"
    if not manifest_file.exists() and not signature_file.exists():
        return result
    result.update(build_type="custom_build", integrity_status="modified", mismatch_scope="manifest")
    try:
        data = manifest_file.read_bytes()
        if len(data) > 2 * 1024 * 1024:
            return result
        manifest = json.loads(data)
        pem = os.environ.get("SUPERWIKI_BUILD_PUBLIC_KEY_PEM", OFFICIAL_BUILD_PUBLIC_KEY_PEM)
        result["mismatch_scope"] = "signature"
        key = serialization.load_pem_public_key(pem.encode())
        if not isinstance(key, Ed25519PublicKey):
            return result
        key.verify(signature_file.read_bytes(), data)
        result["mismatch_scope"] = "manifest"
        if not isinstance(manifest, dict) or manifest.get("app_id") != "superwiki" or \
                manifest.get("brand") != "SuperWiki" or manifest.get("app_version") != __version__ or \
                manifest.get("official_repo") != "https://github.com/fleixweb/superwiki":
            return result
        build_id = manifest.get("build_id")
        if not isinstance(build_id, str) or not re.fullmatch(r"[a-f0-9]{64}", build_id):
            return result
        result["build_id"] = build_id
        hashes = manifest.get("files")
        if not isinstance(hashes, dict) or not hashes:
            return result
        result["mismatch_scope"] = "files"
        core = root / "services/core/src/superwiki_core"
        web = root / "apps/web/dist"
        actual = {file.relative_to(root).as_posix() for file in core.rglob("*.py")}
        actual.update(file.relative_to(root).as_posix() for file in (web / "assets").rglob("*") if file.is_file())
        actual.add("apps/web/dist/index.html")
        if set(hashes) != actual:
            return result
        for relative, digest in hashes.items():
            path = PurePosixPath(relative)
            if path.is_absolute() or ".." in path.parts or "\\" in relative:
                return result
            file = (root / relative).resolve()
            if not file.is_relative_to(root.resolve()) or hashlib.sha256(file.read_bytes()).hexdigest() != digest:
                return result
        result.update(build_type="official_release", integrity_status="verified", mismatch_scope=None)
    except (OSError, ValueError, TypeError, InvalidSignature):
        pass
    return result
