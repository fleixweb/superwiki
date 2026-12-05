#!/usr/bin/env python3
"""Generate an offline Ed25519 signing key pair; never print the private key."""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def generate_keypair(directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    private_path = directory / "superwiki-build-private.pem"
    public_path = directory / "superwiki-build-public.pem"
    if private_path.exists() or public_path.exists():
        raise FileExistsError("Refusing to overwrite an existing signing key pair")
    key = Ed25519PrivateKey.generate()
    private_bytes = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption())
    descriptor = os.open(private_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as file:
        file.write(private_bytes)
    public_path.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                        serialization.PublicFormat.SubjectPublicKeyInfo))
    return private_path, public_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path.home() / ".superwiki-signing")
    args = parser.parse_args()
    private, public = generate_keypair(args.directory)
    print(f"Private key saved outside source control: {private}")
    print(f"Public key (copy into OFFICIAL_BUILD_PUBLIC_KEY_PEM): {public}")
