#!/usr/bin/env python3
"""Sign exact frontend/core bytes using a CI-only Ed25519 private PEM."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from superwiki_core.application.build_files import collect_build_files


def sign_build(root: Path, *, git_commit: str, output_root: Path | None = None) -> dict:
    key = serialization.load_pem_private_key(
        os.environ["SUPERWIKI_BUILD_SIGNING_PRIVATE_KEY"].encode(), password=None,
    )
    if not isinstance(key, Ed25519PrivateKey):
        raise TypeError("Build signing requires an Ed25519 private key")
    core = root / "services/core/src/superwiki_core"
    web = root / "apps/web/dist"
    files = collect_build_files(root)
    required = [web / "index.html", core / "__init__.py", core / "seed/default_fields.json",
                root / "services/core/alembic.ini", root / "services/core/migrations/env.py"]
    if any(file not in files for file in required):
        raise ValueError("Build the frontend and provide core sources, seeds and migrations before signing")
    # Read the package version without importing modules from the signed build.
    import ast
    assignments = ast.parse((core / "__init__.py").read_text(encoding="utf-8")).body
    version = next(ast.literal_eval(node.value) for node in assignments
                   if isinstance(node, ast.Assign) and any(
                       isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets))
    payload = {
        "app_id": "superwiki", "app_version": version, "git_commit": git_commit,
        "brand": "SuperWiki", "official_repo": "https://github.com/fleixweb/superwiki",
        "files": {file.relative_to(root).as_posix(): hashlib.sha256(file.read_bytes()).hexdigest()
                  for file in sorted(files)},
    }
    payload["build_id"] = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    data = json.dumps(payload, sort_keys=True, indent=2).encode() + b"\n"
    destination = output_root or root
    destination.mkdir(parents=True, exist_ok=True)
    if output_root:
        for file in files:
            target = destination / file.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)
    (destination / "build-manifest.json").write_bytes(data)
    (destination / "build-manifest.sig").write_bytes(key.sign(data))
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output-root", type=Path)
    args = parser.parse_args()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=args.root, text=True).strip()
    manifest = sign_build(args.root, git_commit=commit, output_root=args.output_root)
    print(f"Signed {len(manifest['files'])} files; build_id={manifest['build_id']}")
