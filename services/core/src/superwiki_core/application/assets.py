from __future__ import annotations

import hashlib
import mimetypes
import os
import platform
import re
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.application.errors import DomainServiceError
from superwiki_core.domain.enums import AssetScopeType
from superwiki_core.infrastructure.db.models.product import Asset
from superwiki_core.infrastructure.storage import LocalFileStorage

ALLOWED_IMAGE_MIMES = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/webp",
        "image/gif",
    }
)
MAX_IMAGE_BYTES = 25 * 1024 * 1024  # 25 MB


def _tighten_asset_visibility(asset: Asset, role: str, visibility: str | None) -> None:
    if role == "catalog_card" or visibility == "internal_only":
        asset.metadata_jsonb = {**(asset.metadata_jsonb or {}), "visibility": "internal_only"}


def _detect_image_mime(filename: str, data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    guessed, _ = mimetypes.guess_type(filename)
    if guessed in ALLOWED_IMAGE_MIMES:
        return guessed
    raise DomainServiceError(
        "UNSUPPORTED_MEDIA_TYPE",
        f"Unsupported image format for '{filename}'. Allowed: PNG, JPEG, WebP, GIF.",
        status_code=400,
    )


async def ingest_image_bytes(
    session: AsyncSession,
    *,
    storage: LocalFileStorage,
    filename: str,
    data: bytes,
    role: str = "product_photo",
    visibility: str | None = None,
    caption: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> Asset:
    if not data:
        raise DomainServiceError("EMPTY_FILE", "Image file is empty.", status_code=400)
    if len(data) > MAX_IMAGE_BYTES:
        raise DomainServiceError(
            "FILE_TOO_LARGE",
            f"Image exceeds {MAX_IMAGE_BYTES // (1024 * 1024)} MB limit.",
            status_code=413,
        )

    mime_type = _detect_image_mime(filename, data)
    digest = hashlib.sha256(data).hexdigest()

    existing = await session.scalar(
        select(Asset).where(Asset.sha256 == digest, Asset.mime_type == mime_type).limit(1)
    )
    if existing is not None and storage.exists(existing.storage_key):
        _tighten_asset_visibility(existing, role, visibility or (metadata or {}).get("visibility"))
        await session.flush()
        return existing

    stored = storage.save_bytes("media", filename, data)
    meta = dict(metadata or {})
    meta.setdefault("role", role)
    if caption:
        meta["caption"] = caption

    asset = Asset(
        storage_key=stored.storage_key,
        original_filename=Path(filename).name[:256],
        mime_type=mime_type,
        byte_size=stored.byte_size,
        sha256=stored.sha256,
        scope_type=AssetScopeType.INSTANCE.value,
        metadata_jsonb=meta,
    )
    _tighten_asset_visibility(asset, role, visibility or meta.get("visibility"))
    session.add(asset)
    await session.flush()
    return asset


_WIN_DRIVE_RE = re.compile(r"^([A-Za-z]):[\\/](.*)$")


def _is_wsl() -> bool:
    return bool(
        os.environ.get("WSL_DISTRO_NAME")
        or os.environ.get("WSL_INTEROP")
        or "microsoft" in platform.release().lower()
    )


def resolve_local_file_path(file_path: str) -> Path:
    """Resolve local paths, mapping Windows drive paths only when running on WSL."""
    cleaned = file_path.strip().strip('"').strip("'")
    if os.name == "posix":
        m = _WIN_DRIVE_RE.match(cleaned)
        if m:
            if not _is_wsl():
                raise DomainServiceError(
                    "ASSET_FILE_NOT_FOUND",
                    "Windows drive paths require Windows or WSL; use a local POSIX path.",
                    status_code=404,
                )
            drive = m.group(1).lower()
            rest = m.group(2).replace("\\", "/")
            return Path(f"/mnt/{drive}/{rest}").resolve()
    return Path(cleaned).expanduser().resolve()


async def ingest_local_image_path(
    session: AsyncSession,
    *,
    storage: LocalFileStorage,
    file_path: str,
    role: str = "product_photo",
    visibility: str | None = None,
    caption: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> Asset:
    target = resolve_local_file_path(file_path)
    if not target.is_file():
        raise DomainServiceError(
            "ASSET_FILE_NOT_FOUND",
            f"Local image file not found: {file_path}",
            status_code=404,
        )
    data = target.read_bytes()
    return await ingest_image_bytes(
        session,
        storage=storage,
        filename=target.name,
        data=data,
        role=role,
        visibility=visibility,
        caption=caption,
        metadata=metadata,
    )


def format_asset_ref(
    asset: Asset,
    *,
    role: str | None = None,
    caption: str | None = None,
    visibility: str | None = None,
) -> dict[str, Any]:
    meta = asset.metadata_jsonb or {}
    eff_role = role or meta.get("role") or "product_photo"
    is_internal = (
        meta.get("visibility") == "internal_only"
        or meta.get("role") == "catalog_card"
        or eff_role == "catalog_card"
        or visibility == "internal_only"
    )
    eff_visibility = "internal_only" if is_internal else "public"
    return {
        "asset_id": str(asset.id),
        "url": f"/api/v1/assets/{asset.id}",
        "role": eff_role,
        "visibility": eff_visibility,
        "filename": asset.original_filename,
        "mime_type": asset.mime_type,
        "byte_size": asset.byte_size,
        "sha256": asset.sha256,
        "caption": caption if caption is not None else meta.get("caption"),
    }


async def normalize_image_refs(
    session: AsyncSession,
    *,
    storage: LocalFileStorage,
    raw_images: list[Any],
) -> list[dict[str, Any]]:
    """Normalize a list of image specs (local paths, asset_ids, or dicts) into persisted Asset refs."""
    refs: list[dict[str, Any]] = []
    for item in raw_images:
        if isinstance(item, str):
            asset = await ingest_local_image_path(session, storage=storage, file_path=item)
            refs.append(format_asset_ref(asset))
            continue
        if not isinstance(item, dict):
            continue

        role = str(item.get("role") or "product_photo")
        visibility = item.get("visibility")
        caption = item.get("caption")
        if item.get("asset_id"):
            asset_uuid = uuid.UUID(str(item["asset_id"]))
            asset = await session.get(Asset, asset_uuid)
            if asset is None:
                raise DomainServiceError("NOT_FOUND", f"Asset not found: {item['asset_id']}", status_code=404)
            _tighten_asset_visibility(asset, role, visibility)
            await session.flush()
            refs.append(format_asset_ref(asset, role=role, caption=caption))
        elif item.get("path"):
            asset = await ingest_local_image_path(
                session,
                storage=storage,
                file_path=str(item["path"]),
                role=role,
                visibility=visibility,
                caption=caption,
            )
            refs.append(format_asset_ref(asset, role=role, caption=caption))
    return refs
