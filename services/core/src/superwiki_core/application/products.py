from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.application.audit import record_audit
from superwiki_core.application.auth import ActorContext
from superwiki_core.application.errors import DomainServiceError
from superwiki_core.application.fields import get_latest_field_definition
from superwiki_core.application.telemetry import telemetry_operation
from superwiki_core.domain.enums import FieldValueType, ProductVersionStatus
from superwiki_core.domain.fields import FieldValidationError, validate_and_normalize_value
from superwiki_core.infrastructure.db.base import utcnow
from superwiki_core.infrastructure.db.models.field import FieldDefinition
from superwiki_core.infrastructure.db.models.product import (
    Asset,
    Product,
    ProductFieldValue,
    ProductVersion,
)


def _extract_display_value(fv: ProductFieldValue) -> Any:
    vtype = FieldValueType(fv.value_type)
    if vtype in (FieldValueType.TEXT, FieldValueType.LONG_TEXT, FieldValueType.URL):
        return fv.locale_values_jsonb if fv.locale_values_jsonb else fv.value_text
    if vtype == FieldValueType.NUMBER:
        return fv.value_num
    if vtype == FieldValueType.RANGE:
        return {
            "min": fv.value_num_min,
            "max": fv.value_num_max,
            "min_inclusive": fv.range_min_inclusive,
            "max_inclusive": fv.range_max_inclusive,
            "unit": fv.standard_unit,
        }
    if vtype == FieldValueType.BOOLEAN:
        return fv.value_bool
    if vtype == FieldValueType.DATE:
        return fv.value_date.isoformat() if fv.value_date else None
    if vtype == FieldValueType.SINGLE_SELECT:
        return fv.option_keys[0] if fv.option_keys else None
    if vtype == FieldValueType.MULTI_SELECT:
        return fv.option_keys or []
    return fv.structured_value_jsonb


async def _upsert_field_values_for_version(
    session: AsyncSession,
    *,
    product_id: uuid.UUID,
    version_id: uuid.UUID,
    fields: list[dict[str, Any]],
) -> None:
    for item in fields:
        field_key = item["field_key"]
        raw_value = item.get("value")
        unit = item.get("unit")

        field_def = await get_latest_field_definition(session, field_key)
        if field_def is None:
            raise DomainServiceError(
                "FIELD_NOT_FOUND",
                f"Field definition '{field_key}' does not exist.",
                status_code=422,
            )

        allowed_opts = (
            {opt["option_key"] for opt in field_def.options_jsonb if "option_key" in opt}
            if field_def.options_jsonb
            else None
        )
        try:
            normalized = validate_and_normalize_value(
                FieldValueType(field_def.value_type),
                raw_value,
                unit=unit,
                standard_unit=field_def.standard_unit,
                allowed_option_keys=allowed_opts,
            )
        except FieldValidationError as exc:
            raise DomainServiceError(
                "FIELD_VALIDATION_ERROR",
                f"Field '{field_key}': {exc}",
                status_code=422,
            ) from exc

        existing = await session.scalar(
            select(ProductFieldValue).where(
                ProductFieldValue.product_version_id == version_id,
                ProductFieldValue.field_key == field_key,
            )
        )
        if existing is None:
            existing = ProductFieldValue(
                product_id=product_id,
                product_version_id=version_id,
                field_definition_id=field_def.id,
                field_key=field_key,
                value_type=field_def.value_type,
                schema_version=field_def.definition_version,
            )
            session.add(existing)
        else:
            existing.field_definition_id = field_def.id
            existing.value_type = field_def.value_type
            existing.schema_version = field_def.definition_version

        existing.value_text = normalized.value_text
        existing.value_num = normalized.value_num
        existing.value_num_min = normalized.value_num_min
        existing.value_num_max = normalized.value_num_max
        existing.range_min_inclusive = normalized.range_min_inclusive
        existing.range_max_inclusive = normalized.range_max_inclusive
        existing.value_bool = normalized.value_bool
        existing.value_date = normalized.value_date
        existing.option_keys = normalized.option_keys
        existing.display_unit = normalized.display_unit
        existing.standard_unit = normalized.standard_unit
        existing.locale_values_jsonb = normalized.locale_values or {}
        existing.structured_value_jsonb = normalized.structured_value

    await session.flush()


async def build_schema_snapshot_for_version(
    session: AsyncSession,
    version_id: uuid.UUID,
) -> dict[str, Any]:
    """Capture immutable field definition metadata snapshot at publish time."""
    fvs = list(
        (
            await session.scalars(
                select(ProductFieldValue).where(ProductFieldValue.product_version_id == version_id)
            )
        ).all()
    )
    def_ids = {fv.field_definition_id for fv in fvs}
    if not def_ids:
        return {"fields": {}}

    defs = list(
        (await session.scalars(select(FieldDefinition).where(FieldDefinition.id.in_(def_ids)))).all()
    )
    snapshot_fields: dict[str, Any] = {}
    for d in defs:
        snapshot_fields[d.field_key] = {
            "field_definition_id": str(d.id),
            "definition_version": d.definition_version,
            "group_key": d.group_key,
            "value_type": d.value_type,
            "label_i18n": d.label_i18n,
            "standard_unit": d.standard_unit,
            "options": d.options_jsonb,
            "schema": d.schema_jsonb,
        }
    return {"fields": snapshot_fields}


@telemetry_operation("product_created", "core")
async def create_product_draft(
    session: AsyncSession,
    *,
    actor: ActorContext,
    display_name: str,
    model_code: str | None = None,
    product_code: str | None = None,
    fields: list[dict[str, Any]] | None = None,
) -> tuple[Product, ProductVersion]:
    if actor.actor_type != "admin":
        raise DomainServiceError("SCOPE_DENIED", "Only admin can directly create product drafts.", status_code=403)

    product = Product(product_code=product_code, current_published_version_id=None)
    session.add(product)
    await session.flush()

    version = ProductVersion(
        product_id=product.id,
        version_number=1,
        status=ProductVersionStatus.DRAFT.value,
        display_name=display_name,
        model_code=model_code,
    )
    session.add(version)
    await session.flush()

    if fields:
        await _upsert_field_values_for_version(
            session,
            product_id=product.id,
            version_id=version.id,
            fields=fields,
        )

    await record_audit(
        session,
        actor_type=actor.actor_type,
        credential_id=actor.credential_id,
        resource_type="product_version",
        resource_id=str(version.id),
        action="create_product_draft",
        metadata={"product_id": str(product.id), "version_number": 1},
    )
    return product, version


def sync_version_header_from_fields(
    version: ProductVersion,
    fields: list[dict[str, Any]],
    removed_keys: set[str] | None = None,
) -> None:
    """Keep ProductVersion header (display_name, model_code) synchronized with dynamic fields."""
    if removed_keys and "model_code" in removed_keys:
        version.model_code = None
    for item in fields:
        fk = item.get("field_key")
        val = item.get("value")
        if fk == "product_name" and isinstance(val, str) and val.strip():
            version.display_name = val.strip()
        elif fk == "model_code":
            version.model_code = str(val).strip() or None if val is not None else None


async def update_draft_fields(
    session: AsyncSession,
    *,
    actor: ActorContext,
    product_id: uuid.UUID,
    version_id: uuid.UUID,
    fields: list[dict[str, Any]],
) -> ProductVersion:
    if actor.actor_type != "admin":
        raise DomainServiceError("SCOPE_DENIED", "Only admin can edit drafts directly.", status_code=403)

    version = await session.scalar(
        select(ProductVersion).where(
            ProductVersion.id == version_id,
            ProductVersion.product_id == product_id,
        )
    )
    if version is None:
        raise DomainServiceError("NOT_FOUND", "Product version not found.", status_code=404)
    if version.status != ProductVersionStatus.DRAFT.value:
        raise DomainServiceError(
            "VERSION_IMMUTABLE",
            f"Cannot edit version in status '{version.status}'; published versions are immutable.",
            status_code=409,
        )

    await _upsert_field_values_for_version(
        session,
        product_id=product_id,
        version_id=version.id,
        fields=fields,
    )
    sync_version_header_from_fields(version, fields)
    await session.flush()
    await record_audit(
        session,
        actor_type=actor.actor_type,
        credential_id=actor.credential_id,
        resource_type="product_version",
        resource_id=str(version.id),
        action="update_draft_fields",
        metadata={"field_keys": [f["field_key"] for f in fields]},
    )
    return version


async def publish_product_version(
    session: AsyncSession,
    *,
    actor: ActorContext,
    product_id: uuid.UUID,
    version_id: uuid.UUID,
    published_by: str = "admin",
) -> ProductVersion:
    if actor.actor_type != "admin":
        raise DomainServiceError(
            "SCOPE_DENIED",
            "Only admin confirmation can publish a product version.",
            status_code=403,
        )

    product = await session.get(Product, product_id)
    if product is None or product.is_deleted:
        raise DomainServiceError("NOT_FOUND", "Product not found.", status_code=404)

    version = await session.scalar(
        select(ProductVersion).where(
            ProductVersion.id == version_id,
            ProductVersion.product_id == product_id,
        )
    )
    if version is None:
        raise DomainServiceError("NOT_FOUND", "Product version not found.", status_code=404)
    if version.status != ProductVersionStatus.DRAFT.value:
        raise DomainServiceError(
            "INVALID_STATE",
            f"Only draft versions can be published (current: {version.status}).",
            status_code=409,
        )

    # Archive previous published version if any
    if product.current_published_version_id is not None:
        prev = await session.get(ProductVersion, product.current_published_version_id)
        if prev is not None and prev.status == ProductVersionStatus.PUBLISHED.value:
            prev.status = ProductVersionStatus.ARCHIVED.value

    version.schema_snapshot_jsonb = await build_schema_snapshot_for_version(session, version.id)
    version.status = ProductVersionStatus.PUBLISHED.value
    version.published_at = utcnow()
    version.published_by = published_by
    product.current_published_version_id = version.id
    await session.flush()

    # Automatically keep derived search blocks & embeddings in sync on publish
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
        product_version_id=version.id,
        embedding_provider=sel.provider,
        embedding_profile=profile,
    )

    await record_audit(
        session,
        actor_type=actor.actor_type,
        credential_id=actor.credential_id,
        resource_type="product_version",
        resource_id=str(version.id),
        action="publish_product_version",
        metadata={"product_id": str(product.id), "version_number": version.version_number},
    )
    return version


async def get_version_fields_map(
    session: AsyncSession,
    version_id: uuid.UUID,
) -> dict[str, Any]:
    fvs = list(
        (
            await session.scalars(
                select(ProductFieldValue).where(ProductFieldValue.product_version_id == version_id)
            )
        ).all()
    )
    return {fv.field_key: _extract_display_value(fv) for fv in fvs}


async def get_internal_only_field_keys(session: AsyncSession) -> tuple[set[str], set[str]]:
    """Return (internal_field_keys, internal_labels) for all latest fields marked internal_only."""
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
    seen: set[str] = set()
    internal_keys: set[str] = set()
    internal_labels: set[str] = set()
    for r in rows:
        if r.field_key in seen:
            continue
        seen.add(r.field_key)
        caps = r.capabilities_jsonb or {}
        if caps.get("visibility") == "internal_only":
            internal_keys.add(r.field_key)
            for lbl in (r.label_i18n or {}).values():
                if isinstance(lbl, str) and lbl.strip():
                    internal_labels.add(lbl.strip())
            internal_labels.add(r.field_key)
    return internal_keys, internal_labels


def _filter_external_images(raw_val: Any, internal_asset_ids: set[uuid.UUID] | None = None) -> Any:
    if not isinstance(raw_val, dict):
        return raw_val

    def is_public(item: dict[str, Any]) -> bool:
        if item.get("visibility") == "internal_only" or item.get("role") == "catalog_card":
            return False
        try:
            return uuid.UUID(str(item.get("asset_id"))) not in (internal_asset_ids or set())
        except ValueError:
            return True

    items = raw_val.get("items")
    if isinstance(items, list):
        public_items = [it for it in items if isinstance(it, dict) and is_public(it)]
        if not public_items:
            return None
        return {"asset_id": public_items[0].get("asset_id"), "items": public_items}
    if not is_public(raw_val):
        return None
    return raw_val


async def _get_internal_image_asset_ids(session: AsyncSession, raw_val: Any) -> set[uuid.UUID]:
    if not isinstance(raw_val, dict):
        return set()
    items = raw_val.get("items")
    refs = items if isinstance(items, list) else [raw_val]
    asset_ids: set[uuid.UUID] = set()
    for item in refs:
        if isinstance(item, dict):
            try:
                asset_ids.add(uuid.UUID(str(item.get("asset_id"))))
            except ValueError:
                continue
    if not asset_ids:
        return set()
    rows = await session.execute(
        select(Asset.id, Asset.metadata_jsonb).where(Asset.id.in_(asset_ids))
    )
    return {
        asset_id
        for asset_id, metadata in rows
        if (metadata or {}).get("visibility") == "internal_only"
        or (metadata or {}).get("role") == "catalog_card"
    }


async def get_published_product_detail(
    session: AsyncSession,
    *,
    product_id: uuid.UUID,
    version_id: uuid.UUID | None = None,
    audience: str = "external",
) -> dict[str, Any]:
    """Read published product version only. Never exposes drafts.

    When audience == 'external', physically strips all fields marked `internal_only`
    and internal-only images (e.g. raw `catalog_card`).
    """
    product = await session.get(Product, product_id)
    if product is None or product.is_deleted:
        raise DomainServiceError("NOT_FOUND", "Product not found.", status_code=404)

    target_vid = version_id or product.current_published_version_id
    if target_vid is None:
        raise DomainServiceError(
            "NOT_PUBLISHED",
            "Product has no published version.",
            status_code=404,
        )

    version = await session.scalar(
        select(ProductVersion).where(
            ProductVersion.id == target_vid,
            ProductVersion.product_id == product_id,
        )
    )
    if version is None or version.status == ProductVersionStatus.DRAFT.value:
        raise DomainServiceError(
            "NOT_PUBLISHED",
            "Draft versions cannot be read via published product endpoints.",
            status_code=404,
        )

    fields_map = await get_version_fields_map(session, version.id)
    schema_snapshot = version.schema_snapshot_jsonb
    exposed_model_code = version.model_code

    if audience == "external":
        internal_keys, _ = await get_internal_only_field_keys(session)
        fields_map = {k: v for k, v in fields_map.items() if k not in internal_keys}
        if "images" in fields_map:
            internal_asset_ids = await _get_internal_image_asset_ids(session, fields_map["images"])
            filtered_imgs = _filter_external_images(fields_map["images"], internal_asset_ids)
            if filtered_imgs is None:
                fields_map.pop("images", None)
            else:
                fields_map["images"] = filtered_imgs
        if "model_code" in internal_keys:
            exposed_model_code = None
        if isinstance(schema_snapshot, dict) and isinstance(schema_snapshot.get("fields"), dict):
            schema_snapshot = {
                **schema_snapshot,
                "fields": {
                    k: v for k, v in schema_snapshot["fields"].items() if k not in internal_keys
                },
            }

    return {
        "product_id": str(product.id),
        "product_code": product.product_code,
        "version_id": str(version.id),
        "version_number": version.version_number,
        "status": version.status,
        "display_name": version.display_name,
        "model_code": exposed_model_code,
        "audience": audience,
        "published_at": version.published_at.isoformat() if version.published_at else None,
        "fields": fields_map,
        "schema_snapshot": schema_snapshot,
    }


async def list_product_versions(
    session: AsyncSession,
    *,
    product_id: uuid.UUID,
    include_drafts: bool = False,
) -> list[ProductVersion]:
    stmt = (
        select(ProductVersion)
        .where(ProductVersion.product_id == product_id)
        .order_by(desc(ProductVersion.version_number))
    )
    if not include_drafts:
        stmt = stmt.where(ProductVersion.status != ProductVersionStatus.DRAFT.value)
    return list((await session.scalars(stmt)).all())


async def next_version_number(session: AsyncSession, product_id: uuid.UUID) -> int:
    max_num = await session.scalar(
        select(func.max(ProductVersion.version_number)).where(ProductVersion.product_id == product_id)
    )
    return (max_num or 0) + 1
