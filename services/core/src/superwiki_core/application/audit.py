from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.infrastructure.db.models.governance import AuditLog


async def record_audit(
    session: AsyncSession,
    *,
    actor_type: str,
    resource_type: str,
    action: str,
    resource_id: str | None = None,
    credential_id: uuid.UUID | None = None,
    website_id: uuid.UUID | None = None,
    channel_id: uuid.UUID | None = None,
    outcome: str = "success",
    error_code: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_type=actor_type,
        credential_id=credential_id,
        website_id=website_id,
        channel_id=channel_id,
        resource_type=resource_type,
        resource_id=resource_id,
        action=action,
        outcome=outcome,
        error_code=error_code,
        metadata_jsonb=metadata or {},
    )
    session.add(entry)
    await session.flush()
    return entry
