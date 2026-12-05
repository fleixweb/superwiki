"""Exercise the real Rust embed/extract code without Tauri's native GUI dependencies."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sign_build_manifest import sign_build
from superwiki_core.application.integrity import inspect_build


def verify() -> None:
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
