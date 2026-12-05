from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.domain.enums import CredentialType
from superwiki_core.infrastructure.db.base import utcnow
from superwiki_core.infrastructure.db.models.access import Credential


class AuthError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 401) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class ActorContext:
    actor_type: str  # "admin", "agent", "widget"
    credential_id: uuid.UUID | None = None
    website_id: uuid.UUID | None = None
    channel_id: uuid.UUID | None = None
    allowed_scopes: dict[str, Any] = field(default_factory=dict)

    def can_perform(self, action: str) -> bool:
        if self.actor_type == "admin":
            return True
        allowed_actions = self.allowed_scopes.get("actions")
        if allowed_actions is None:
            return False
        return action in allowed_actions

    def check_product_scope(self, product_id: uuid.UUID) -> bool:
        if self.actor_type == "admin":
            return True
        raw_ids = self.allowed_scopes.get("product_ids")
        if raw_ids is None:
            return True
        if not isinstance(raw_ids, (list, tuple, set)):
            return False
        for raw_id in raw_ids:
            try:
                if uuid.UUID(str(raw_id)) == product_id:
                    return True
            except ValueError:
                continue
        return False

    def check_website_scope(self, target_website_id: uuid.UUID | None) -> bool:
        if self.actor_type == "admin":
            return True
        if self.website_id is None:
            return True
        return target_website_id == self.website_id

    def check_channel_scope(self, target_channel_id: uuid.UUID | None) -> bool:
        if self.actor_type == "admin":
            return True
        if self.channel_id is None:
            return True
        return target_channel_id == self.channel_id


def hash_secret(raw_secret: str) -> str:
    return hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()


async def issue_credential(
    session: AsyncSession,
    *,
    credential_type: CredentialType,
    name: str,
    website_id: uuid.UUID | None = None,
    channel_id: uuid.UUID | None = None,
    allowed_scopes: dict[str, Any] | None = None,
    expires_at: datetime | None = None,
) -> tuple[Credential, str]:
    """Create a credential and return (Credential ORM, plaintext secret shown once)."""
    prefix_map = {
        CredentialType.AGENT_API_KEY: "sw_agt_",
        CredentialType.WIDGET_KEY: "sw_wgt_",
        CredentialType.ADMIN_ACCOUNT: "sw_adm_",
    }
    raw_secret = f"{prefix_map[credential_type]}{secrets.token_urlsafe(32)}"
    cred = Credential(
        credential_type=credential_type.value,
        name=name,
        key_prefix=raw_secret[:14],
        secret_hash=hash_secret(raw_secret),
        website_id=website_id,
        channel_id=channel_id,
        allowed_scopes_jsonb=allowed_scopes or {},
        expires_at=expires_at,
    )
    session.add(cred)
    await session.flush()
    return cred, raw_secret


async def authenticate_credential(
    session: AsyncSession,
    *,
    raw_secret: str,
    expected_type: CredentialType,
) -> ActorContext:
    """Validate credential hash, type isolation, revocation, and expiration."""
    secret_digest = hash_secret(raw_secret)
    cred = await session.scalar(select(Credential).where(Credential.secret_hash == secret_digest))
    if cred is None:
        raise AuthError("AUTH_INVALID", "Invalid credential.", status_code=401)

    if cred.credential_type != expected_type.value:
        raise AuthError(
            "CREDENTIAL_TYPE_MISMATCH",
            f"Credential type '{cred.credential_type}' cannot access '{expected_type.value}' endpoint.",
            status_code=403,
        )

    now = utcnow()
    if cred.revoked_at is not None:
        raise AuthError("CREDENTIAL_REVOKED", "Credential has been revoked.", status_code=401)
    if cred.expires_at is not None and cred.expires_at <= now:
        raise AuthError("CREDENTIAL_EXPIRED", "Credential has expired.", status_code=401)

    cred.last_used_at = now
    await session.flush()

    actor_map = {
        CredentialType.ADMIN_ACCOUNT: "admin",
        CredentialType.AGENT_API_KEY: "agent",
        CredentialType.WIDGET_KEY: "widget",
    }
    return ActorContext(
        actor_type=actor_map[expected_type],
        credential_id=cred.id,
        website_id=cred.website_id,
        channel_id=cred.channel_id,
        allowed_scopes=dict(cred.allowed_scopes_jsonb or {}),
    )
