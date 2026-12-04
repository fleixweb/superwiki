from __future__ import annotations

import uuid
from copy import deepcopy
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.application.audit import record_audit
from superwiki_core.application.auth import ActorContext
from superwiki_core.application.errors import DomainServiceError
from superwiki_core.application.fields import get_latest_field_definition
from superwiki_core.application.products import (
    _upsert_field_values_for_version,
    build_schema_snapshot_for_version,
    get_published_product_detail,
    get_version_fields_map,
    next_version_number,
    sync_version_header_from_fields,
)
from superwiki_core.domain.enums import FieldValueType, ProductVersionStatus, ProposalStatus
from superwiki_core.domain.fields import FieldValidationError, validate_and_normalize_value
from superwiki_core.domain.proposals import build_diff_preview, compute_proposal_content_hash
from superwiki_core.infrastructure.db.base import utcnow
from superwiki_core.infrastructure.db.models.governance import ChangeProposal
from superwiki_core.infrastructure.db.models.product import (
    Product,
    ProductFieldValue,
    ProductRelation,
    ProductVersion,
)


async def create_change_proposal(
    session: AsyncSession,
    *,
    actor: ActorContext,
    product_id: uuid.UUID,
    base_version_id: uuid.UUID,
    summary: str,
    proposed_changes: list[dict[str, Any]],
) -> ChangeProposal:
    """Create an immutable change proposal with diff preview (never publishes directly)."""
    if actor.actor_type == "widget":
        raise DomainServiceError("SCOPE_DENIED", "Widget credentials cannot submit product proposals.", status_code=403)
    if actor.actor_type == "agent" and not actor.can_perform("propose_changes"):
        raise DomainServiceError("SCOPE_DENIED", "Agent credential lacks 'propose_changes' scope.", status_code=403)
    if not actor.check_product_scope(product_id):
        raise DomainServiceError("SCOPE_DENIED", "Product is outside credential scope.", status_code=403)

    product = await session.get(Product, product_id)
    if product is None or product.is_deleted:
        raise DomainServiceError("NOT_FOUND", "Product not found.", status_code=404)

    if product.current_published_version_id != base_version_id:
        raise DomainServiceError(
            "VERSION_CONFLICT",
            "base_version_id does not match the product's current published version.",
            status_code=409,
        )

    # Validate each proposed field change up front
    for change in proposed_changes:
        field_key = change.get("field_key")
        action = change.get("action")
        if not field_key or action not in ("set", "remove"):
            raise DomainServiceError("VALIDATION_ERROR", "Each change requires field_key and action (set|remove).", status_code=422)
        field_def = await get_latest_field_definition(session, field_key)
        if field_def is None:
            raise DomainServiceError("FIELD_NOT_FOUND", f"Unknown field_key '{field_key}'.", status_code=422)
        if (
            actor.actor_type == "agent"
            and (field_def.capabilities_jsonb or {}).get("visibility") == "internal_only"
        ):
            raise DomainServiceError(
                "SCOPE_DENIED", "Agents cannot propose changes to internal fields.", status_code=403
            )
        if action == "set":
            allowed_opts = (
                {opt["option_key"] for opt in field_def.options_jsonb if "option_key" in opt}
                if field_def.options_jsonb
                else None
            )
            try:
                validate_and_normalize_value(
                    FieldValueType(field_def.value_type),
                    change.get("value"),
                    unit=change.get("unit"),
                    standard_unit=field_def.standard_unit,
                    allowed_option_keys=allowed_opts,
                )
            except FieldValidationError as exc:
                raise DomainServiceError("FIELD_VALIDATION_ERROR", f"Field '{field_key}': {exc}", status_code=422) from exc

    if actor.actor_type == "agent":
        detail = await get_published_product_detail(
            session, product_id=product_id, version_id=base_version_id, audience="external"
        )
        current_fields = detail["fields"]
    else:
        current_fields = await get_version_fields_map(session, base_version_id)
    diff_preview = build_diff_preview(current_fields, proposed_changes)
    content_hash = compute_proposal_content_hash(str(product_id), str(base_version_id), proposed_changes)

    proposal = ChangeProposal(
        product_id=product_id,
        base_version_id=base_version_id,
        summary=summary,
        proposed_changes_jsonb=proposed_changes,
        diff_preview_jsonb=diff_preview,
        content_hash=content_hash,
        status=ProposalStatus.PENDING_REVIEW.value,
        created_by_credential_id=actor.credential_id,
    )
    session.add(proposal)
    await session.flush()

    await record_audit(
        session,
        actor_type=actor.actor_type,
        credential_id=actor.credential_id,
        website_id=actor.website_id,
        channel_id=actor.channel_id,
        resource_type="change_proposal",
        resource_id=str(proposal.id),
        action="create_change_proposal",
        metadata={"product_id": str(product_id), "base_version_id": str(base_version_id), "content_hash": content_hash},
    )
    return proposal


async def confirm_proposal_and_publish(
    session: AsyncSession,
    *,
    actor: ActorContext,
    proposal_id: uuid.UUID,
    confirmed_by: str = "admin",
) -> tuple[ChangeProposal, ProductVersion]:
    """Admin-only confirmation: applies proposal onto base version and publishes a new immutable version."""
    if actor.actor_type != "admin":
        raise DomainServiceError(
            "SCOPE_DENIED",
            "Only admin confirmation can publish a change proposal (API Key / MCP cannot self-publish).",
            status_code=403,
        )

    proposal = await session.get(ChangeProposal, proposal_id)
    if proposal is None:
        raise DomainServiceError("NOT_FOUND", "Change proposal not found.", status_code=404)
    if proposal.status != ProposalStatus.PENDING_REVIEW.value:
        raise DomainServiceError(
            "INVALID_STATE",
            f"Proposal is not pending review (status: {proposal.status}).",
            status_code=409,
        )

    # Recompute content hash to detect tampering
    expected_hash = compute_proposal_content_hash(
        str(proposal.product_id),
        str(proposal.base_version_id),
        proposal.proposed_changes_jsonb,
    )
    if expected_hash != proposal.content_hash:
        raise DomainServiceError("CONTENT_HASH_MISMATCH", "Proposal content hash verification failed.", status_code=409)

    product = await session.get(Product, proposal.product_id)
    if product is None or product.is_deleted:
        raise DomainServiceError("NOT_FOUND", "Target product not found.", status_code=404)

    # Optimistic concurrency lock: reject if a newer version was already published
    if product.current_published_version_id != proposal.base_version_id:
        proposal.status = ProposalStatus.CONFLICTED.value
        await session.flush()
        await record_audit(
            session,
            actor_type=actor.actor_type,
            credential_id=actor.credential_id,
            resource_type="change_proposal",
            resource_id=str(proposal.id),
            action="confirm_change_proposal",
            outcome="failure",
            error_code="VERSION_CONFLICT",
        )
        raise DomainServiceError(
            "VERSION_CONFLICT",
            "A newer product version has been published since this proposal was created.",
            status_code=409,
        )

    base_version = await session.get(ProductVersion, proposal.base_version_id)
    if base_version is None:
        raise DomainServiceError("NOT_FOUND", "Base version not found.", status_code=404)

    # Create new version cloning existing field values from base_version
    new_ver_num = await next_version_number(session, product.id)
    new_version = ProductVersion(
        product_id=product.id,
        version_number=new_ver_num,
        status=ProductVersionStatus.DRAFT.value,
        display_name=base_version.display_name,
        model_code=base_version.model_code,
        base_version_id=base_version.id,
    )
    session.add(new_version)
    await session.flush()

    remove_keys = {c["field_key"] for c in proposal.proposed_changes_jsonb if c["action"] == "remove"}
    existing_fvs = list(
        (
            await session.scalars(
                select(ProductFieldValue).where(ProductFieldValue.product_version_id == base_version.id)
            )
        ).all()
    )
    for fv in existing_fvs:
        if fv.field_key in remove_keys:
            continue
        session.add(
            ProductFieldValue(
                product_id=fv.product_id,
                product_version_id=new_version.id,
                field_definition_id=fv.field_definition_id,
                field_key=fv.field_key,
                value_type=fv.value_type,
                schema_version=fv.schema_version,
                value_text=fv.value_text,
                value_num=fv.value_num,
                value_num_min=fv.value_num_min,
                value_num_max=fv.value_num_max,
                range_min_inclusive=fv.range_min_inclusive,
                range_max_inclusive=fv.range_max_inclusive,
                value_bool=fv.value_bool,
                value_date=fv.value_date,
                option_keys=list(fv.option_keys) if fv.option_keys is not None else None,
                display_unit=fv.display_unit,
                standard_unit=fv.standard_unit,
                asset_id=fv.asset_id,
                locale_values_jsonb=dict(fv.locale_values_jsonb),
                structured_value_jsonb=dict(fv.structured_value_jsonb) if fv.structured_value_jsonb is not None else None,
            )
        )
    await session.flush()

    set_changes = [c for c in proposal.proposed_changes_jsonb if c["action"] == "set"]
    if set_changes:
        await _upsert_field_values_for_version(
            session,
            product_id=product.id,
            version_id=new_version.id,
            fields=set_changes,
        )
    sync_version_header_from_fields(new_version, set_changes, removed_keys=remove_keys)

    # Clone existing product relations onto the new published version
    existing_rels = list(
        (
            await session.scalars(
                select(ProductRelation).where(ProductRelation.product_version_id == base_version.id)
            )
        ).all()
    )
    for rel in existing_rels:
        session.add(
            ProductRelation(
                product_version_id=new_version.id,
                subject_id=rel.subject_id,
                predicate=rel.predicate,
                object_id=rel.object_id,
                object_type=rel.object_type,
                status=rel.status,
                confidence=rel.confidence,
                properties_jsonb=deepcopy(rel.properties_jsonb or {}),
            )
        )

    # Archive base version & publish new version atomically
    base_version.status = ProductVersionStatus.ARCHIVED.value
    new_version.schema_snapshot_jsonb = await build_schema_snapshot_for_version(session, new_version.id)
    new_version.status = ProductVersionStatus.PUBLISHED.value
    new_version.published_at = utcnow()
    new_version.published_by = confirmed_by
    product.current_published_version_id = new_version.id

    proposal.status = ProposalStatus.CONFIRMED.value
    proposal.confirmed_by = confirmed_by
    proposal.confirmed_at = utcnow()
    proposal.published_version_id = new_version.id
    await session.flush()

    # Keep derived search blocks & embeddings in sync on proposal publish
    from superwiki_core.application.indexing import (
        ensure_active_embedding_profile,
        rebuild_product_version_index,
    )
    from superwiki_core.infrastructure.providers.selector import get_embedding_selection

    sel = get_embedding_selection()
    profile = None
    if sel.provider is not None and sel.profile_key and sel.model_name and sel.dimensions:
        profile = await ensure_active_embedding_profile(
            session,
            profile_key=sel.profile_key,
            provider=sel.provider_name,
            model_name=sel.model_name,
            dimensions=sel.dimensions,
        )
    await rebuild_product_version_index(
        session,
        product_version_id=new_version.id,
        embedding_provider=sel.provider,
        embedding_profile=profile,
    )

    await record_audit(
        session,
        actor_type=actor.actor_type,
        credential_id=actor.credential_id,
        resource_type="change_proposal",
        resource_id=str(proposal.id),
        action="confirm_change_proposal",
        metadata={
            "product_id": str(product.id),
            "published_version_id": str(new_version.id),
            "version_number": new_ver_num,
        },
    )
    return proposal, new_version
