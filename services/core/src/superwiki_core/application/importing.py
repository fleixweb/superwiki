from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.application.assets import normalize_image_refs
from superwiki_core.application.audit import record_audit
from superwiki_core.application.auth import ActorContext
from superwiki_core.application.errors import DomainServiceError
from superwiki_core.application.products import create_product_draft, publish_product_version
from superwiki_core.domain.enums import CandidateReviewStatus, ImportJobStatus
from superwiki_core.infrastructure.db.base import utcnow
from superwiki_core.infrastructure.db.models.importing import AsyncTask, ImportCandidate, ImportJob
from superwiki_core.infrastructure.parsers import ParsedProductCandidate
from superwiki_core.infrastructure.parsers.pdf import parse_pdf_bytes
from superwiki_core.infrastructure.parsers.spreadsheet import parse_csv_bytes, parse_xlsx_bytes
from superwiki_core.infrastructure.queue import (
    claim_next_task,
    enqueue_task,
    mark_task_failed,
    mark_task_succeeded,
)
from superwiki_core.infrastructure.storage import LocalFileStorage

DEFAULT_RETENTION_DAYS = 30


async def push_external_import_candidates(
    session: AsyncSession,
    *,
    actor: ActorContext,
    source_type: str,
    source_label: str,
    products: list[dict[str, Any]],
    idempotency_key: str | None = None,
) -> tuple[ImportJob, list[ImportCandidate], bool]:
    """Allow Codex/dsh or external AI agents to push structured candidates into review queue."""
    if actor.actor_type == "widget":
        raise DomainServiceError("SCOPE_DENIED", "Widget credentials cannot push import candidates.", status_code=403)
    if actor.actor_type == "agent" and not actor.can_perform("push_import_candidates"):
        raise DomainServiceError(
            "SCOPE_DENIED",
            "Agent credential lacks 'push_import_candidates' scope.",
            status_code=403,
        )

    if idempotency_key:
        existing_job = await session.scalar(
            select(ImportJob).where(ImportJob.idempotency_key == idempotency_key)
        )
        if existing_job is not None:
            existing_cands = list(
                (
                    await session.scalars(
                        select(ImportCandidate)
                        .where(ImportCandidate.import_job_id == existing_job.id)
                        .order_by(ImportCandidate.candidate_index.asc())
                    )
                ).all()
            )
            return existing_job, existing_cands, False

    job = ImportJob(
        source_type=source_type,
        source_label=source_label,
        idempotency_key=idempotency_key,
        status=ImportJobStatus.REVIEW_REQUIRED.value,
        parser_version="external-agent-v0.1",
        retention_until=utcnow() + timedelta(days=DEFAULT_RETENTION_DAYS),
        created_by_credential_id=actor.credential_id,
    )
    session.add(job)
    await session.flush()

    storage = LocalFileStorage()
    candidates: list[ImportCandidate] = []
    for idx, prod in enumerate(products):
        fields_list = list(prod.get("fields", []))
        raw_images = prod.get("images")
        if isinstance(raw_images, list) and raw_images:
            refs = await normalize_image_refs(session, storage=storage, raw_images=raw_images)
            if refs:
                fields_list = [f for f in fields_list if f.get("field_key") != "images"]
                fields_list.append(
                    {
                        "field_key": "images",
                        "value": {"asset_id": refs[0]["asset_id"], "items": refs},
                    }
                )
        cand = ImportCandidate(
            import_job_id=job.id,
            candidate_index=idx,
            display_name=prod["display_name"],
            model_code=prod.get("model_code"),
            fields_jsonb=fields_list,
            source_locator_jsonb=prod.get("source_locator", {"type": source_type, "label": source_label}),
            confidence=prod.get("confidence", 0.85),
            review_status=CandidateReviewStatus.PENDING.value,
        )
        session.add(cand)
        candidates.append(cand)
    await session.flush()

    await record_audit(
        session,
        actor_type=actor.actor_type,
        credential_id=actor.credential_id,
        resource_type="import_job",
        resource_id=str(job.id),
        action="push_import_candidates",
        metadata={"source_type": source_type, "candidate_count": len(candidates)},
    )
    return job, candidates, True


async def submit_file_import_job(
    session: AsyncSession,
    *,
    actor: ActorContext,
    storage: LocalFileStorage,
    source_type: str,
    filename: str,
    data: bytes,
    idempotency_key: str | None = None,
) -> tuple[ImportJob, AsyncTask, bool]:
    if actor.actor_type != "admin":
        raise DomainServiceError("SCOPE_DENIED", "Only admin can upload import files.", status_code=403)

    if idempotency_key:
        existing_job = await session.scalar(
            select(ImportJob).where(ImportJob.idempotency_key == idempotency_key)
        )
        if existing_job is not None:
            task = await session.scalar(
                select(AsyncTask).where(AsyncTask.idempotency_key == f"import:{idempotency_key}")
            )
            if task is not None:
                return existing_job, task, False

    stored = storage.save_bytes("imports", filename, data)
    job = ImportJob(
        source_type=source_type,
        source_label=filename,
        source_storage_key=stored.storage_key,
        source_sha256=stored.sha256,
        idempotency_key=idempotency_key,
        status=ImportJobStatus.PROCESSING.value,
        parser_version=f"{source_type}-v0.1",
        retention_until=utcnow() + timedelta(days=DEFAULT_RETENTION_DAYS),
        created_by_credential_id=actor.credential_id,
    )
    session.add(job)
    await session.flush()

    task, _ = await enqueue_task(
        session,
        task_type="parse_import_job",
        payload={"import_job_id": str(job.id)},
        idempotency_key=f"import:{idempotency_key}" if idempotency_key else None,
    )

    await record_audit(
        session,
        actor_type=actor.actor_type,
        credential_id=actor.credential_id,
        resource_type="import_job",
        resource_id=str(job.id),
        action="submit_file_import",
        metadata={"source_type": source_type, "filename": filename, "task_id": str(task.id)},
    )
    return job, task, True


def _serialize_parsed_candidates(
    job_id: uuid.UUID,
    parsed: list[ParsedProductCandidate],
) -> list[ImportCandidate]:
    rows: list[ImportCandidate] = []
    for idx, item in enumerate(parsed):
        rows.append(
            ImportCandidate(
                import_job_id=job_id,
                candidate_index=idx,
                display_name=item.display_name,
                model_code=item.model_code,
                fields_jsonb=[asdict(f) for f in item.fields],
                source_locator_jsonb=item.source_locator,
                confidence=item.confidence,
                review_status=CandidateReviewStatus.PENDING.value,
            )
        )
    return rows


async def process_next_import_task(
    session: AsyncSession,
    *,
    worker_id: str,
    storage: LocalFileStorage,
) -> AsyncTask | None:
    """Claim and execute one queued import parsing task."""
    task = await claim_next_task(
        session,
        worker_id=worker_id,
        task_types=["parse_import_job"],
    )
    if task is None:
        return None

    job_id = uuid.UUID(task.payload_jsonb["import_job_id"])
    job = await session.get(ImportJob, job_id)
    if job is None:
        await mark_task_failed(session, task.id, error_code="JOB_NOT_FOUND", error_detail="ImportJob missing.")
        return task

    try:
        if not job.source_storage_key:
            raise ValueError("ImportJob has no source_storage_key.")
        raw_bytes = storage.read_bytes(job.source_storage_key)

        if job.source_type == "csv":
            parsed = parse_csv_bytes(raw_bytes, job.source_label)
        elif job.source_type == "xlsx":
            parsed = parse_xlsx_bytes(raw_bytes)
        elif job.source_type == "pdf":
            parsed = parse_pdf_bytes(raw_bytes, job.source_label)
        else:
            raise ValueError(f"Unsupported file import source_type: {job.source_type}")

        # Prevent duplicate candidates on retry
        existing_cands = list(
            (
                await session.scalars(
                    select(ImportCandidate).where(ImportCandidate.import_job_id == job.id)
                )
            ).all()
        )
        if not existing_cands:
            for cand in _serialize_parsed_candidates(job.id, parsed):
                session.add(cand)

        job.status = ImportJobStatus.REVIEW_REQUIRED.value
        job.error_code = None
        job.error_detail = None
        await mark_task_succeeded(session, task.id, result={"candidate_count": len(parsed)})
        await session.flush()
    except Exception as exc:  # noqa: BLE001
        job.status = ImportJobStatus.FAILED.value
        job.retry_count += 1
        job.error_code = "PARSE_FAILED"
        job.error_detail = str(exc)
        await mark_task_failed(session, task.id, error_code="PARSE_FAILED", error_detail=str(exc))
        await session.flush()

    return task


async def review_import_candidate(
    session: AsyncSession,
    *,
    actor: ActorContext,
    job_id: uuid.UUID,
    candidate_id: uuid.UUID,
    decision: str,  # "approve" | "edit" | "reject"
    edited_fields: list[dict[str, Any]] | None = None,
    display_name: str | None = None,
    publish_immediately: bool = False,
    reviewed_by: str = "admin",
) -> ImportCandidate:
    if actor.actor_type != "admin":
        raise DomainServiceError("SCOPE_DENIED", "Only admin can review import candidates.", status_code=403)
    if decision not in ("approve", "edit", "reject"):
        raise DomainServiceError("VALIDATION_ERROR", f"Invalid review decision: {decision}", status_code=422)

    job = await session.get(ImportJob, job_id)
    if job is None:
        raise DomainServiceError("NOT_FOUND", "Import job not found.", status_code=404)

    cand = await session.scalar(
        select(ImportCandidate).where(
            ImportCandidate.id == candidate_id,
            ImportCandidate.import_job_id == job_id,
        )
    )
    if cand is None:
        raise DomainServiceError("NOT_FOUND", "Import candidate not found.", status_code=404)

    # Idempotency guard: do not re-create product if candidate already materialized
    if cand.target_product_id is not None and decision != "reject":
        return cand

    now = utcnow()
    cand.reviewed_by = reviewed_by
    cand.reviewed_at = now

    if decision == "reject":
        cand.review_status = CandidateReviewStatus.REJECTED.value
        await session.flush()
        await record_audit(
            session,
            actor_type=actor.actor_type,
            credential_id=actor.credential_id,
            resource_type="import_candidate",
            resource_id=str(cand.id),
            action="reject_import_candidate",
            metadata={"import_job_id": str(job_id)},
        )
        return cand

    final_fields = edited_fields if (decision == "edit" and edited_fields is not None) else cand.fields_jsonb
    final_name = display_name or cand.display_name

    product, version = await create_product_draft(
        session,
        actor=actor,
        display_name=final_name,
        model_code=cand.model_code,
        fields=final_fields,
    )
    if publish_immediately:
        version = await publish_product_version(
            session,
            actor=actor,
            product_id=product.id,
            version_id=version.id,
            published_by=reviewed_by,
        )

    cand.review_status = (
        CandidateReviewStatus.EDITED.value if decision == "edit" else CandidateReviewStatus.APPROVED.value
    )
    cand.reviewed_fields_jsonb = final_fields
    cand.target_product_id = product.id
    cand.target_version_id = version.id

    # Mark job published if all candidates have been reviewed and at least one published
    all_cands = list(
        (await session.scalars(select(ImportCandidate).where(ImportCandidate.import_job_id == job_id))).all()
    )
    if all(c.review_status != CandidateReviewStatus.PENDING.value for c in all_cands) and publish_immediately:
        job.status = ImportJobStatus.PUBLISHED.value

    await session.flush()
    await record_audit(
        session,
        actor_type=actor.actor_type,
        credential_id=actor.credential_id,
        resource_type="import_candidate",
        resource_id=str(cand.id),
        action="review_import_candidate",
        metadata={
            "import_job_id": str(job_id),
            "decision": decision,
            "product_id": str(product.id),
            "version_id": str(version.id),
            "published": publish_immediately,
        },
    )
    return cand


async def delete_import_source_material(
    session: AsyncSession,
    *,
    actor: ActorContext,
    storage: LocalFileStorage,
    job_id: uuid.UUID,
    force: bool = False,
) -> ImportJob:
    """Delete raw source file without affecting any published product versions."""
    if actor.actor_type != "admin":
        raise DomainServiceError("SCOPE_DENIED", "Only admin can delete import source files.", status_code=403)

    job = await session.get(ImportJob, job_id)
    if job is None:
        raise DomainServiceError("NOT_FOUND", "Import job not found.", status_code=404)

    protected = {
        ImportJobStatus.PROCESSING.value,
        ImportJobStatus.REVIEW_REQUIRED.value,
        ImportJobStatus.FAILED.value,
    }
    if job.status in protected and not force:
        raise DomainServiceError(
            "SOURCE_IN_USE",
            f"Cannot delete source material while job is in '{job.status}' state without force=true.",
            status_code=409,
        )

    if job.source_storage_key:
        storage.delete(job.source_storage_key)
        job.source_storage_key = None

    job.status = ImportJobStatus.DELETED.value
    job.source_deleted_at = utcnow()
    await session.flush()

    await record_audit(
        session,
        actor_type=actor.actor_type,
        credential_id=actor.credential_id,
        resource_type="import_job",
        resource_id=str(job.id),
        action="delete_import_source",
        metadata={"force": force},
    )
    return job
