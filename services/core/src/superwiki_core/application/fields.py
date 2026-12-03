from __future__ import annotations

import re
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.application.audit import record_audit
from superwiki_core.application.auth import ActorContext
from superwiki_core.application.errors import DomainServiceError
from superwiki_core.domain.enums import FieldGroup, FieldValueType, LifecycleStatus
from superwiki_core.domain.fields import is_definition_change_compatible
from superwiki_core.infrastructure.db.models.field import FieldDefinition

FIELD_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,63}$")


async def list_latest_field_definitions(
    session: AsyncSession,
    *,
    include_deprecated: bool = False,
) -> list[FieldDefinition]:
    """Return the latest definition version per field_key."""
    rows = list(
        (
            await session.scalars(
                select(FieldDefinition).order_by(
                    FieldDefinition.field_key.asc(),
                    desc(FieldDefinition.definition_version),
                )
            )
        ).all()
    )
    latest_by_key: dict[str, FieldDefinition] = {}
    for row in rows:
        if row.field_key not in latest_by_key:
            latest_by_key[row.field_key] = row

    result = list(latest_by_key.values())
    if not include_deprecated:
        result = [r for r in result if r.lifecycle == LifecycleStatus.ACTIVE.value]
    result.sort(key=lambda r: (r.sort_order, r.field_key))
    return result


async def get_latest_field_definition(
    session: AsyncSession,
    field_key: str,
) -> FieldDefinition | None:
    return await session.scalar(
        select(FieldDefinition)
        .where(FieldDefinition.field_key == field_key)
        .order_by(desc(FieldDefinition.definition_version))
        .limit(1)
    )


async def create_field_definition(
    session: AsyncSession,
    *,
    actor: ActorContext,
    field_key: str,
    group_key: FieldGroup,
    value_type: FieldValueType,
    label_i18n: dict[str, str],
    description_i18n: dict[str, str] | None = None,
    standard_unit: str | None = None,
    default_display_unit: str | None = None,
    options: list[dict[str, Any]] | None = None,
    schema: dict[str, Any] | None = None,
    capabilities: dict[str, Any] | None = None,
    sort_order: int = 1000,
) -> FieldDefinition:
    if actor.actor_type != "admin":
        raise DomainServiceError("SCOPE_DENIED", "Only admin can create field definitions.", status_code=403)
    if not FIELD_KEY_PATTERN.match(field_key):
        raise DomainServiceError(
            "VALIDATION_ERROR",
            f"Invalid field_key '{field_key}': must match ^[a-z][a-z0-9_]{{1,63}}$.",
            status_code=422,
        )

    existing = await get_latest_field_definition(session, field_key)
    if existing is not None:
        raise DomainServiceError(
            "FIELD_ALREADY_EXISTS",
            f"Field '{field_key}' already exists.",
            status_code=409,
        )

    caps = {"is_builtin": False, "searchable": True, "filterable": True, "comparable": True, "ai_enabled": True}
    if capabilities:
        caps.update(capabilities)
    caps["is_builtin"] = False

    field_def = FieldDefinition(
        field_key=field_key,
        definition_version=1,
        group_key=group_key.value,
        value_type=value_type.value,
        lifecycle=LifecycleStatus.ACTIVE.value,
        label_i18n=label_i18n,
        description_i18n=description_i18n or {},
        standard_unit=standard_unit,
        default_display_unit=default_display_unit or standard_unit,
        options_jsonb=options or [],
        schema_jsonb=schema or {},
        capabilities_jsonb=caps,
        sort_order=sort_order,
    )
    session.add(field_def)
    await session.flush()

    await record_audit(
        session,
        actor_type=actor.actor_type,
        credential_id=actor.credential_id,
        resource_type="field_definition",
        resource_id=f"{field_key}@v1",
        action="create_field_definition",
        metadata={"group_key": group_key.value, "value_type": value_type.value},
    )
    return field_def


async def update_field_definition(
    session: AsyncSession,
    *,
    actor: ActorContext,
    field_key: str,
    value_type: FieldValueType | None = None,
    label_i18n: dict[str, str] | None = None,
    standard_unit: str | None = None,
    options: list[dict[str, Any]] | None = None,
    capabilities: dict[str, Any] | None = None,
    sort_order: int | None = None,
) -> tuple[FieldDefinition, bool]:
    """Update a field definition.

    Returns (FieldDefinition, created_new_version).
    Incompatible type or standard_unit changes automatically fork a new definition_version
    and deprecate the old version so historical product versions remain intact.
    """
    if actor.actor_type != "admin":
        raise DomainServiceError("SCOPE_DENIED", "Only admin can update field definitions.", status_code=403)

    current = await get_latest_field_definition(session, field_key)
    if current is None:
        raise DomainServiceError("NOT_FOUND", f"Field '{field_key}' not found.", status_code=404)

    target_type = value_type or FieldValueType(current.value_type)
    current_type = FieldValueType(current.value_type)
    unit_changed = standard_unit is not None and standard_unit != current.standard_unit
    compatible = is_definition_change_compatible(current_type, target_type) and not unit_changed

    if compatible:
        current.value_type = target_type.value
        if label_i18n is not None:
            current.label_i18n = label_i18n
        if options is not None:
            current.options_jsonb = options
        if capabilities is not None:
            merged_caps = dict(current.capabilities_jsonb or {})
            merged_caps.update(capabilities)
            current.capabilities_jsonb = merged_caps
        if sort_order is not None:
            current.sort_order = sort_order
        await session.flush()

        await record_audit(
            session,
            actor_type=actor.actor_type,
            credential_id=actor.credential_id,
            resource_type="field_definition",
            resource_id=f"{field_key}@v{current.definition_version}",
            action="update_field_definition_in_place",
        )
        return current, False

    # Incompatible change: deprecate old version and create v+1
    current.lifecycle = LifecycleStatus.DEPRECATED.value
    new_ver = current.definition_version + 1
    new_def = FieldDefinition(
        field_key=current.field_key,
        definition_version=new_ver,
        group_key=current.group_key,
        value_type=target_type.value,
        lifecycle=LifecycleStatus.ACTIVE.value,
        label_i18n=label_i18n if label_i18n is not None else dict(current.label_i18n),
        description_i18n=dict(current.description_i18n),
        standard_unit=standard_unit if standard_unit is not None else current.standard_unit,
        default_display_unit=standard_unit if standard_unit is not None else current.default_display_unit,
        options_jsonb=options if options is not None else list(current.options_jsonb),
        schema_jsonb=dict(current.schema_jsonb),
        capabilities_jsonb={**(current.capabilities_jsonb or {}), **(capabilities or {})},
        sort_order=sort_order if sort_order is not None else current.sort_order,
    )
    session.add(new_def)
    await session.flush()

    await record_audit(
        session,
        actor_type=actor.actor_type,
        credential_id=actor.credential_id,
        resource_type="field_definition",
        resource_id=f"{field_key}@v{new_ver}",
        action="fork_field_definition_version",
        metadata={
            "previous_version": current.definition_version,
            "previous_type": current_type.value,
            "new_type": target_type.value,
        },
    )
    return new_def, True
