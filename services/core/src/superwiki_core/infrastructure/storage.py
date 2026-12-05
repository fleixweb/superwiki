from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path

from superwiki_core.config import settings


@dataclass(frozen=True)
class StoredObject:
    storage_key: str
    sha256: str
    byte_size: int


class LocalFileStorage:
    """Platform-adapted persistent local directory storage with path-traversal guard."""

    def __init__(self, root_dir: str | Path | None = None) -> None:
        self.root = Path(root_dir or settings.storage_root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, storage_key: str) -> Path:
        target = (self.root / storage_key).resolve()
        if not target.is_relative_to(self.root):
            raise ValueError(f"Unsafe storage key outside storage root: {storage_key}")
        return target

    def save_bytes(self, category: str, filename: str, data: bytes) -> StoredObject:
        digest = hashlib.sha256(data).hexdigest()
        suffix = Path(filename).suffix.lower()[:16]
        key = f"{category}/{uuid.uuid4().hex}{suffix}"
        path = self._safe_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return StoredObject(storage_key=key, sha256=digest, byte_size=len(data))

    def read_bytes(self, storage_key: str) -> bytes:
        return self._safe_path(storage_key).read_bytes()

    def exists(self, storage_key: str) -> bool:
        return self._safe_path(storage_key).is_file()

    def delete(self, storage_key: str) -> bool:
        target = self._safe_path(storage_key)
        if target.is_file():
            target.unlink()
            return True
        return False
