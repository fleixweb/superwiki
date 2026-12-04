from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.application.errors import DomainServiceError
from superwiki_core.infrastructure.db.models.product import Asset
from superwiki_core.infrastructure.db.session import get_db_session
from superwiki_core.infrastructure.storage import LocalFileStorage

router = APIRouter(prefix="/api/v1/assets", tags=["Assets"])


@router.get("/{asset_id}")
async def get_asset_content(
    asset_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> Response:
    asset = await session.get(Asset, asset_id)
    if asset is None:
        raise DomainServiceError("NOT_FOUND", "Asset not found.", status_code=404)
    storage = LocalFileStorage()
    if not storage.exists(asset.storage_key):
        raise DomainServiceError("ASSET_MISSING", "Asset file missing from storage.", status_code=404)
    data = storage.read_bytes(asset.storage_key)
    return Response(
        content=data,
        media_type=asset.mime_type,
        headers={"Cache-Control": "public, max-age=86400"},
    )
