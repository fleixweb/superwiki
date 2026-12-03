from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.application.auth import ActorContext, AuthError, authenticate_credential
from superwiki_core.config import settings
from superwiki_core.domain.enums import CredentialType
from superwiki_core.infrastructure.db.session import get_db_session


async def require_admin_actor(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    x_local_admin_token: Annotated[str | None, Header(alias="X-Local-Admin-Token")] = None,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> ActorContext:
    # Desktop loopback token path
    if (
        settings.runtime_mode == "desktop"
        and settings.local_admin_token
        and x_local_admin_token
        and secrets.compare_digest(x_local_admin_token, settings.local_admin_token)
    ):
        return ActorContext(actor_type="admin")

    # Admin credential token path (self-hosted or test harness)
    if authorization and authorization.startswith("Bearer "):
        raw = authorization.removeprefix("Bearer ").strip()
        return await authenticate_credential(
            session,
            raw_secret=raw,
            expected_type=CredentialType.ADMIN_ACCOUNT,
        )

    raise AuthError("AUTH_REQUIRED", "Admin authentication required.", status_code=401)


async def require_agent_actor(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> ActorContext:
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthError("AUTH_REQUIRED", "Agent Bearer API key required.", status_code=401)
    raw = authorization.removeprefix("Bearer ").strip()
    return await authenticate_credential(
        session,
        raw_secret=raw,
        expected_type=CredentialType.AGENT_API_KEY,
    )
