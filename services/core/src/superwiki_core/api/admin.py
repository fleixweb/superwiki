from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Header, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from superwiki_core.api.deps import require_admin_actor
from superwiki_core.application.assets import format_asset_ref, ingest_image_bytes
from superwiki_core.application.auth import ActorContext
from superwiki_core.application.errors import DomainServiceError
from superwiki_core.application.fields import (
    create_field_definition,
    list_latest_field_definitions,
    update_field_definition,
)
from superwiki_core.application.importing import (
    audit_candidate_batch,
    batch_review_import_candidates,
    delete_import_source_material,
    review_import_candidate,
    submit_file_import_job,
)
from superwiki_core.application.indexing import (
    ensure_active_embedding_profile,
    rebuild_all_published_indexes,
)
from superwiki_core.application.integrity import build_root, inspect_build
from superwiki_core.application.products import (
    create_product_draft,
    get_internal_only_field_keys,
    get_published_product_detail,
    get_version_fields_map,
    publish_product_version,
    update_draft_fields,
)
from superwiki_core.application.proposals import confirm_proposal_and_publish
from superwiki_core.application.retrieval import unified_search
from superwiki_core.application.runtime_settings import telemetry_preferences, update_telemetry
from superwiki_core.application.telemetry import telemetry
from superwiki_core.application.updates import update_checker
from superwiki_core.application.workflows import run_preset_workflow
from superwiki_core.config import settings
from superwiki_core.domain.enums import FieldGroup, FieldValueType
from superwiki_core.infrastructure.db.models.governance import AuditLog, ChangeProposal
from superwiki_core.infrastructure.db.models.importing import AsyncTask, ImportCandidate, ImportJob
from superwiki_core.infrastructure.db.models.product import (
    Product,
    ProductFieldValue,
    ProductVersion,
)
from superwiki_core.infrastructure.db.session import get_db_session
from superwiki_core.infrastructure.providers.selector import (
    get_embedding_selection,
    get_embedding_settings_view,
    update_embedding_settings,
)
from superwiki_core.infrastructure.storage import LocalFileStorage

router = APIRouter(prefix="/api/v1/admin", tags=["Admin"])
_embedding_settings_lock = asyncio.Lock()


@router.get("/updates/check")
async def check_updates(
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
    force_refresh: bool = False,
) -> dict[str, Any]:
    return await update_checker.check(settings, force_refresh=force_refresh)


class TelemetrySettingsPayload(BaseModel):
    telemetry_enabled: bool | None = None
    hardware_telemetry_enabled: bool | None = None
    integrity_reporting_enabled: bool | None = None
    reset_install_id: bool = False


def _telemetry_settings_view() -> dict[str, Any]:
    return {"runtime_mode": settings.runtime_mode, "telemetry_supported": settings.runtime_mode == "desktop",
            **telemetry_preferences(settings), "build_info": inspect_build(build_root(settings))}


@router.get("/settings/telemetry")
async def get_telemetry_settings(
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    return await run_in_threadpool(_telemetry_settings_view)


@router.put("/settings/telemetry")
async def put_telemetry_settings(
    payload: TelemetrySettingsPayload,
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    telemetry.clear()
    await run_in_threadpool(update_telemetry, settings,
                            payload.model_dump(exclude_none=True, exclude={"reset_install_id"}),
                            reset_install_id=payload.reset_install_id)
    return await run_in_threadpool(_telemetry_settings_view)


class FieldCreatePayload(BaseModel):
    field_key: str
    group_key: FieldGroup
    value_type: FieldValueType
    label_i18n: dict[str, str]
    description_i18n: dict[str, str] = Field(default_factory=dict)
    standard_unit: str | None = None
    default_display_unit: str | None = None
    options: list[dict[str, Any]] = Field(default_factory=list)
    schema_def: dict[str, Any] = Field(default_factory=dict, alias="schema")
    capabilities: dict[str, Any] = Field(default_factory=dict)
    sort_order: int = 1000


class FieldUpdatePayload(BaseModel):
    value_type: FieldValueType | None = None
    label_i18n: dict[str, str] | None = None
    standard_unit: str | None = None
    options: list[dict[str, Any]] | None = None
    capabilities: dict[str, Any] | None = None
    sort_order: int | None = None


class ProductDraftCreatePayload(BaseModel):
    display_name: str
    model_code: str | None = None
    product_code: str | None = None
    fields: list[dict[str, Any]] = Field(default_factory=list)


class DraftFieldsUpdatePayload(BaseModel):
    fields: list[dict[str, Any]]


class CandidateReviewPayload(BaseModel):
    candidate_id: uuid.UUID
    decision: str
    edited_fields: list[dict[str, Any]] | None = None
    display_name: str | None = None
    publish_immediately: bool = False


@router.get("/fields")
async def list_fields(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
    include_deprecated: bool = False,
) -> list[dict[str, Any]]:
    rows = await list_latest_field_definitions(session, include_deprecated=include_deprecated)
    return [
        {
            "id": str(r.id),
            "field_key": r.field_key,
            "definition_version": r.definition_version,
            "group_key": r.group_key,
            "value_type": r.value_type,
            "lifecycle": r.lifecycle,
            "label_i18n": r.label_i18n,
            "standard_unit": r.standard_unit,
            "capabilities": r.capabilities_jsonb,
            "sort_order": r.sort_order,
        }
        for r in rows
    ]


@router.post("/fields", status_code=201)
async def create_field(
    payload: FieldCreatePayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    fd = await create_field_definition(
        session,
        actor=actor,
        field_key=payload.field_key,
        group_key=payload.group_key,
        value_type=payload.value_type,
        label_i18n=payload.label_i18n,
        description_i18n=payload.description_i18n,
        standard_unit=payload.standard_unit,
        default_display_unit=payload.default_display_unit,
        options=payload.options,
        schema=payload.schema_def,
        capabilities=payload.capabilities,
        sort_order=payload.sort_order,
    )
    await session.commit()
    return {
        "id": str(fd.id),
        "field_key": fd.field_key,
        "definition_version": fd.definition_version,
        "value_type": fd.value_type,
        "capabilities": fd.capabilities_jsonb,
    }


@router.patch("/fields/{field_key}")
async def patch_field(
    field_key: str,
    payload: FieldUpdatePayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    fd, forked = await update_field_definition(
        session,
        actor=actor,
        field_key=field_key,
        value_type=payload.value_type,
        label_i18n=payload.label_i18n,
        standard_unit=payload.standard_unit,
        options=payload.options,
        capabilities=payload.capabilities,
        sort_order=payload.sort_order,
    )
    await session.commit()
    return {
        "id": str(fd.id),
        "field_key": fd.field_key,
        "definition_version": fd.definition_version,
        "value_type": fd.value_type,
        "forked_new_version": forked,
    }


@router.get("/products")
async def list_products(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
    limit: int = 500,
) -> list[dict[str, Any]]:
    products = list(
        (
            await session.scalars(
                select(Product)
                .where(Product.is_deleted.is_(False))
                .order_by(desc(Product.updated_at))
                .limit(min(limit, 2000))
            )
        ).all()
    )
    items: list[dict[str, Any]] = []
    for p in products:
        latest_ver = await session.scalar(
            select(ProductVersion)
            .where(ProductVersion.product_id == p.id)
            .order_by(desc(ProductVersion.version_number))
            .limit(1)
        )
        images: list[dict[str, Any]] = []
        if latest_ver is not None:
            img_fv = await session.scalar(
                select(ProductFieldValue).where(
                    ProductFieldValue.product_version_id == latest_ver.id,
                    ProductFieldValue.field_key == "images",
                )
            )
            if img_fv is not None and isinstance(img_fv.structured_value_jsonb, dict):
                raw_items = img_fv.structured_value_jsonb.get("items")
                if isinstance(raw_items, list):
                    images = [it for it in raw_items if isinstance(it, dict) and it.get("asset_id")]
                elif img_fv.structured_value_jsonb.get("asset_id"):
                    images = [img_fv.structured_value_jsonb]
        items.append(
            {
                "product_id": str(p.id),
                "product_code": p.product_code,
                "current_published_version_id": str(p.current_published_version_id)
                if p.current_published_version_id
                else None,
                "latest_version_id": str(latest_ver.id) if latest_ver else None,
                "latest_version_number": latest_ver.version_number if latest_ver else 0,
                "latest_status": latest_ver.status if latest_ver else None,
                "display_name": latest_ver.display_name if latest_ver else "",
                "model_code": latest_ver.model_code if latest_ver else None,
                "images": images,
                "updated_at": p.updated_at.isoformat(),
            }
        )
    return items


@router.get("/products/{product_id}")
async def get_admin_product_detail(
    product_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
    audience: Literal["internal", "external"] = "internal",
) -> dict[str, Any]:
    product = await session.get(Product, product_id)
    if product is None or product.is_deleted:
        raise DomainServiceError("NOT_FOUND", "Product not found.", status_code=404)

    versions = list(
        (
            await session.scalars(
                select(ProductVersion)
                .where(ProductVersion.product_id == product.id)
                .order_by(desc(ProductVersion.version_number))
            )
        ).all()
    )
    if not versions:
        raise DomainServiceError("NOT_FOUND", "Product version not found.", status_code=404)

    internal_keys, _ = await get_internal_only_field_keys(session)
    if audience == "external" and product.current_published_version_id is not None:
        detail = await get_published_product_detail(
            session,
            product_id=product.id,
            audience="external",
        )
    else:
        latest = versions[0]
        if latest.status == "published":
            detail = await get_published_product_detail(
                session,
                product_id=product.id,
                version_id=latest.id,
                audience=audience,
            )
        else:
            fields_map = await get_version_fields_map(session, latest.id)
            if audience == "external":
                fields_map = {k: v for k, v in fields_map.items() if k not in internal_keys}
                if "images" in fields_map and isinstance(fields_map["images"].get("value"), dict):
                    raw_img = fields_map["images"]["value"]
                    raw_items = raw_img.get("items")
                    if isinstance(raw_items, list):
                        pub_items = [
                            it
                            for it in raw_items
                            if isinstance(it, dict)
                            and it.get("visibility") != "internal_only"
                            and it.get("role") != "catalog_card"
                        ]
                        if pub_items:
                            fields_map["images"] = {
                                **fields_map["images"],
                                "value": {"asset_id": pub_items[0].get("asset_id"), "items": pub_items},
                            }
                        else:
                            fields_map.pop("images", None)
            detail = {
                "product_id": str(product.id),
                "product_code": product.product_code,
                "version_id": str(latest.id),
                "version_number": latest.version_number,
                "status": latest.status,
                "display_name": latest.display_name,
                "model_code": latest.model_code,
                "audience": audience,
                "published_at": None,
                "fields": fields_map,
                "schema_snapshot": latest.schema_snapshot_jsonb or {"fields": {}},
            }

    detail["internal_only_keys"] = sorted(internal_keys)
    detail["versions"] = [
        {
            "version_id": str(v.id),
            "version_number": v.version_number,
            "status": v.status,
            "published_at": v.published_at.isoformat() if v.published_at else None,
        }
        for v in versions
    ]
    return detail


@router.post("/products", status_code=201)
async def create_product(
    payload: ProductDraftCreatePayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    product, version = await create_product_draft(
        session,
        actor=actor,
        display_name=payload.display_name,
        model_code=payload.model_code,
        product_code=payload.product_code,
        fields=payload.fields,
    )
    await session.commit()
    return {
        "product_id": str(product.id),
        "version_id": str(version.id),
        "version_number": version.version_number,
        "status": version.status,
    }


@router.patch("/products/{product_id}/versions/{version_id}")
async def patch_draft(
    product_id: uuid.UUID,
    version_id: uuid.UUID,
    payload: DraftFieldsUpdatePayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    version = await update_draft_fields(
        session,
        actor=actor,
        product_id=product_id,
        version_id=version_id,
        fields=payload.fields,
    )
    await session.commit()
    return {"version_id": str(version.id), "status": version.status}


@router.post("/products/{product_id}/versions/{version_id}/publish")
async def publish_version(
    product_id: uuid.UUID,
    version_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    version = await publish_product_version(
        session,
        actor=actor,
        product_id=product_id,
        version_id=version_id,
    )
    await session.commit()
    return {
        "product_id": str(product_id),
        "version_id": str(version.id),
        "version_number": version.version_number,
        "status": version.status,
        "schema_snapshot": version.schema_snapshot_jsonb,
    }


@router.post("/assets/upload", status_code=201)
async def upload_image_asset(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
    file: Annotated[UploadFile, File(...)],
    role: str = "product_photo",
    caption: str | None = None,
) -> dict[str, Any]:
    data = await file.read()
    storage = LocalFileStorage()
    asset = await ingest_image_bytes(
        session,
        storage=storage,
        filename=file.filename or "image.png",
        data=data,
        role=role,
        caption=caption,
    )
    await session.commit()
    return format_asset_ref(asset, role=role, caption=caption)


@router.post("/products/{product_id}/images", status_code=201)
async def attach_product_image(
    product_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_admin_actor)],
    file: Annotated[UploadFile, File(...)],
    role: str = "product_photo",
    caption: str | None = None,
) -> dict[str, Any]:
    product = await session.get(Product, product_id)
    if product is None or product.is_deleted:
        raise DomainServiceError("NOT_FOUND", "Product not found.", status_code=404)
    latest_ver = await session.scalar(
        select(ProductVersion)
        .where(ProductVersion.product_id == product.id)
        .order_by(desc(ProductVersion.version_number))
        .limit(1)
    )
    if latest_ver is None:
        raise DomainServiceError("NOT_FOUND", "Product version not found.", status_code=404)

    data = await file.read()
    storage = LocalFileStorage()
    asset = await ingest_image_bytes(
        session,
        storage=storage,
        filename=file.filename or "image.png",
        data=data,
        role=role,
        caption=caption,
    )
    new_ref = format_asset_ref(asset, role=role, caption=caption)

    existing_fvs = list(
        (
            await session.scalars(
                select(ProductFieldValue).where(ProductFieldValue.product_version_id == latest_ver.id)
            )
        ).all()
    )
    existing_images: list[dict[str, Any]] = []
    for fv in existing_fvs:
        if fv.field_key == "images" and isinstance(fv.structured_value_jsonb, dict):
            raw_items = fv.structured_value_jsonb.get("items")
            if isinstance(raw_items, list):
                existing_images = [it for it in raw_items if isinstance(it, dict) and it.get("asset_id")]
            elif fv.structured_value_jsonb.get("asset_id"):
                existing_images = [fv.structured_value_jsonb]
    all_images = [*existing_images, new_ref]
    images_payload = {"asset_id": all_images[0]["asset_id"], "items": all_images}

    if latest_ver.status == "draft":
        await update_draft_fields(
            session,
            actor=actor,
            product_id=product.id,
            version_id=latest_ver.id,
            fields=[{"field_key": "images", "value": images_payload}],
        )
        target_ver = latest_ver
    else:
        # Preserve published version immutability: create next version copying existing fields + new image
        next_ver = ProductVersion(
            product_id=product.id,
            version_number=latest_ver.version_number + 1,
            status="draft",
            display_name=latest_ver.display_name,
            model_code=latest_ver.model_code,
        )
        session.add(next_ver)
        await session.flush()
        for fv in existing_fvs:
            if fv.field_key == "images":
                continue
            session.add(
                ProductFieldValue(
                    product_id=fv.product_id,
                    product_version_id=next_ver.id,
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
                    structured_value_jsonb=dict(fv.structured_value_jsonb)
                    if fv.structured_value_jsonb is not None
                    else None,
                )
            )
        await session.flush()
        await update_draft_fields(
            session,
            actor=actor,
            product_id=product.id,
            version_id=next_ver.id,
            fields=[{"field_key": "images", "value": images_payload}],
        )
        target_ver = await publish_product_version(
            session,
            actor=actor,
            product_id=product.id,
            version_id=next_ver.id,
        )

    await session.commit()
    return {
        "product_id": str(product.id),
        "version_id": str(target_ver.id),
        "version_number": target_ver.version_number,
        "image": new_ref,
        "images": all_images,
    }


@router.get("/proposals")
async def list_proposals(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
    limit: int = 100,
) -> list[dict[str, Any]]:
    rows = list(
        (
            await session.scalars(
                select(ChangeProposal).order_by(desc(ChangeProposal.created_at)).limit(min(limit, 500))
            )
        ).all()
    )
    return [
        {
            "proposal_id": str(p.id),
            "product_id": str(p.product_id),
            "base_version_id": str(p.base_version_id),
            "summary": p.summary,
            "status": p.status,
            "content_hash": p.content_hash,
            "diff_preview": p.diff_preview_jsonb,
            "created_at": p.created_at.isoformat(),
        }
        for p in rows
    ]


@router.post("/proposals/{proposal_id}/confirm")
async def confirm_proposal(
    proposal_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    try:
        proposal, version = await confirm_proposal_and_publish(
            session,
            actor=actor,
            proposal_id=proposal_id,
        )
    except DomainServiceError as exc:
        if exc.code == "VERSION_CONFLICT":
            # Persist conflicted proposal status and failure audit log before returning 409
            await session.commit()
        raise
    await session.commit()
    return {
        "proposal_id": str(proposal.id),
        "status": proposal.status,
        "published_version_id": str(version.id),
        "version_number": version.version_number,
    }


@router.get("/audit-logs")
async def list_audit_logs(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
    limit: int = 50,
) -> list[dict[str, Any]]:
    rows = list(
        (
            await session.scalars(
                select(AuditLog).order_by(desc(AuditLog.occurred_at)).limit(min(limit, 200))
            )
        ).all()
    )
    return [
        {
            "id": str(r.id),
            "occurred_at": r.occurred_at.isoformat(),
            "actor_type": r.actor_type,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "action": r.action,
            "outcome": r.outcome,
            "error_code": r.error_code,
        }
        for r in rows
    ]


@router.get("/imports")
async def list_import_jobs(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
    limit: int = 100,
) -> list[dict[str, Any]]:
    rows = list(
        (
            await session.scalars(
                select(ImportJob).order_by(desc(ImportJob.created_at)).limit(min(limit, 500))
            )
        ).all()
    )
    return [
        {
            "import_job_id": str(j.id),
            "source_type": j.source_type,
            "source_label": j.source_label,
            "status": j.status,
            "parser_version": j.parser_version,
            "retry_count": j.retry_count,
            "error_code": j.error_code,
            "created_at": j.created_at.isoformat(),
        }
        for j in rows
    ]


@router.post("/imports", status_code=202)
async def upload_import_file(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_admin_actor)],
    file: Annotated[UploadFile, File(...)],
    source_type: str = "csv",
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> dict[str, Any]:
    data = await file.read()
    storage = LocalFileStorage()
    job, task, created = await submit_file_import_job(
        session,
        actor=actor,
        storage=storage,
        source_type=source_type,
        filename=file.filename or f"upload.{source_type}",
        data=data,
        idempotency_key=idempotency_key,
    )
    await session.commit()
    return {
        "import_job_id": str(job.id),
        "task_id": str(task.id),
        "status": job.status,
        "created_new": created,
    }


@router.get("/imports/{job_id}/candidates")
async def list_import_candidates(
    job_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> list[dict[str, Any]]:
    rows = list(
        (
            await session.scalars(
                select(ImportCandidate)
                .where(ImportCandidate.import_job_id == job_id)
                .order_by(ImportCandidate.candidate_index.asc())
            )
        ).all()
    )
    computed = audit_candidate_batch(
        [
            {
                "display_name": c.display_name,
                "model_code": c.model_code,
                "confidence": c.confidence,
                "fields": c.fields_jsonb,
            }
            for c in rows
        ]
    )
    return [
        {
            "candidate_id": str(c.id),
            "display_name": c.display_name,
            "model_code": c.model_code,
            "fields": c.fields_jsonb,
            "source_locator": c.source_locator_jsonb,
            "confidence": c.confidence,
            "review_status": c.review_status,
            "review_warnings": (c.source_locator_jsonb or {}).get("_review_warnings")
            or computed.get(idx, []),
            "target_product_id": str(c.target_product_id) if c.target_product_id else None,
            "target_version_id": str(c.target_version_id) if c.target_version_id else None,
        }
        for idx, c in enumerate(rows)
    ]


class BatchReviewPayload(BaseModel):
    publish_immediately: bool = True
    skip_flagged: bool = True


@router.post("/imports/{job_id}/review-batch")
async def review_candidates_batch(
    job_id: uuid.UUID,
    payload: BatchReviewPayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    res = await batch_review_import_candidates(
        session,
        actor=actor,
        job_id=job_id,
        publish_immediately=payload.publish_immediately,
        skip_flagged=payload.skip_flagged,
    )
    await session.commit()
    return res


@router.post("/imports/{job_id}/review")
async def review_candidate(
    job_id: uuid.UUID,
    payload: CandidateReviewPayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    cand = await review_import_candidate(
        session,
        actor=actor,
        job_id=job_id,
        candidate_id=payload.candidate_id,
        decision=payload.decision,
        edited_fields=payload.edited_fields,
        display_name=payload.display_name,
        publish_immediately=payload.publish_immediately,
    )
    await session.commit()
    return {
        "candidate_id": str(cand.id),
        "review_status": cand.review_status,
        "target_product_id": str(cand.target_product_id) if cand.target_product_id else None,
        "target_version_id": str(cand.target_version_id) if cand.target_version_id else None,
    }


@router.delete("/imports/{job_id}/source")
async def delete_import_source(
    job_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_admin_actor)],
    force: bool = False,
) -> dict[str, Any]:
    storage = LocalFileStorage()
    job = await delete_import_source_material(
        session,
        actor=actor,
        storage=storage,
        job_id=job_id,
        force=force,
    )
    await session.commit()
    return {"import_job_id": str(job.id), "status": job.status}


@router.get("/tasks/{task_id}")
async def get_task_status(
    task_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    task = await session.get(AsyncTask, task_id)
    if task is None:
        raise DomainServiceError("NOT_FOUND", "Task not found.", status_code=404)
    return {
        "task_id": str(task.id),
        "task_type": task.task_type,
        "status": task.status,
        "progress": task.progress,
        "attempt": task.attempt,
        "error_code": task.error_code,
        "result": task.result_jsonb,
    }


@router.get("/tasks/{task_id}/events")
async def stream_task_events(
    task_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> EventSourceResponse:
    task = await session.get(AsyncTask, task_id)
    if task is None:
        raise DomainServiceError("NOT_FOUND", "Task not found.", status_code=404)

    async def event_gen():
        yield {
            "event": "progress",
            "data": f'{{"task_id": "{task.id}", "status": "{task.status}", "progress": {task.progress}}}',
        }

    return EventSourceResponse(event_gen())


class AdminSearchPayload(BaseModel):
    query: str = ""
    strategy: str = "hybrid_default"
    top_k: int = Field(default=10, ge=1, le=50)
    filters: list[dict[str, Any]] | None = None


class AdminWorkflowPayload(BaseModel):
    query: str
    top_k: int = Field(default=5, ge=1, le=20)
    filters: list[dict[str, Any]] | None = None


@router.post("/search")
async def admin_search(
    payload: AdminSearchPayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    sel = get_embedding_selection()
    return await unified_search(
        session,
        query=payload.query,
        strategy=payload.strategy,
        filters=payload.filters,
        top_k=payload.top_k,
        embedding_provider=sel.provider,
        embedding_profile_key=sel.profile_key,
        audience="internal",
    )


@router.post("/workflows/{workflow_key}/run")
async def admin_run_workflow(
    workflow_key: str,
    payload: AdminWorkflowPayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    sel = get_embedding_selection()
    res = await run_preset_workflow(
        session,
        actor=actor,
        workflow_key=workflow_key,
        query=payload.query,
        filters=payload.filters,
        top_k=payload.top_k,
        embedding_provider=sel.provider,
        embedding_profile_key=sel.profile_key,
    )
    await session.commit()
    return res


class EmbeddingSettingsUpdatePayload(BaseModel):
    embedding_mode: Literal["auto", "cloud", "local_onnx", "none"] | None = None
    embedding_api_base: str | None = None
    embedding_api_key: str | None = None
    clear_embedding_api_key: bool = False
    embedding_model: str | None = None
    embedding_dimensions: int | None = Field(default=None, ge=32, le=4096)
    local_embedding_enabled: bool | None = None
    local_embedding_model: str | None = None
    local_embedding_dimensions: int | None = Field(default=None, ge=32, le=4096)
    local_embedding_cache_dir: str | None = None
    local_embedding_hf_endpoint: str | None = None
    local_embedding_idle_ttl_seconds: float | None = Field(default=None, ge=10.0, le=86400.0)


@router.get("/settings/runtime-info")
async def get_runtime_info(
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    return {
        "runtime_mode": settings.runtime_mode,
        "database_url": settings.database_url,
        "storage_root": str(Path(settings.storage_root).resolve()),
    }


@router.get("/settings/embedding")
async def get_embedding_settings(
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    return get_embedding_settings_view()


@router.put("/settings/embedding")
async def put_embedding_settings(
    payload: EmbeddingSettingsUpdatePayload,
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True, exclude={"clear_embedding_api_key"})
    async with _embedding_settings_lock:
        return await run_in_threadpool(
            update_embedding_settings,
            updates,
            clear_embedding_api_key=payload.clear_embedding_api_key,
        )


@router.post("/indexes/rebuild")
async def rebuild_indexes(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _actor: Annotated[ActorContext, Depends(require_admin_actor)],
) -> dict[str, Any]:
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
    count = await rebuild_all_published_indexes(
        session,
        embedding_provider=sel.provider,
        embedding_profile=profile,
    )
    await session.commit()
    return {
        "rebuilt_products": count,
        "embedding_provider": sel.provider_name,
        "embedding_model": sel.model_name,
    }
