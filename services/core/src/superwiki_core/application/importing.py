from __future__ import annotations

import asyncio
import statistics
import time
import uuid
from dataclasses import asdict
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.application.assets import normalize_image_refs
from superwiki_core.application.audit import record_audit
from superwiki_core.application.auth import ActorContext
from superwiki_core.application.errors import DomainServiceError
from superwiki_core.application.products import create_product_draft, publish_product_version
from superwiki_core.application.telemetry import file_size_bucket, telemetry
from superwiki_core.domain.enums import CandidateReviewStatus, ImportJobStatus
from superwiki_core.domain.units import UnitConversionError, convert_to_standard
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


def audit_candidate_batch(candidates_data: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    """Generic, industry-agnostic quality & anomaly audit across a batch of import candidates.

    Detects:
    - Numeric outliers (>= 5x or <= 0.2x batch median when >= 5 samples exist for a field)
    - Invalid range fields (min > max)
    - Duplicate (display_name, model_code) pairs in the same batch
    - Low confidence (< 0.75) or agent-supplied uncertain_fields / review_flags
    """
    warnings_by_idx: dict[int, list[dict[str, Any]]] = {i: [] for i in range(len(candidates_data))}
    numeric_samples: dict[str, list[tuple[int, float]]] = {}
    field_base_unit: dict[str, str] = {}
    seen_identity: dict[tuple[str, str], int] = {}

    for idx, prod in enumerate(candidates_data):
        name = str(prod.get("display_name") or "").strip()
        model = str(prod.get("model_code") or "").strip()
        if not name:
            warnings_by_idx[idx].append(
                {"code": "MISSING_NAME", "message": "缺少产品名称"}
            )
        if name or model:
            ident = (name.lower(), model.lower())
            if ident in seen_identity:
                warnings_by_idx[idx].append(
                    {
                        "code": "DUPLICATE_IN_BATCH",
                        "message": f"与同批次第 {seen_identity[ident] + 1} 条产品名称和型号完全重复",
                    }
                )
            else:
                seen_identity[ident] = idx

        conf = prod.get("confidence")
        if isinstance(conf, (int, float)) and conf < 0.75:
            warnings_by_idx[idx].append(
                {"code": "LOW_CONFIDENCE", "message": f"识别置信度偏低 ({conf:.2f})，建议复核原图"}
            )

        for key in ("review_flags", "uncertain_fields"):
            extra = prod.get(key)
            if isinstance(extra, list) and extra:
                warnings_by_idx[idx].append(
                    {
                        "code": "AGENT_UNCERTAIN",
                        "fields": extra[:10],
                        "message": f"AI 标注待复核项：{', '.join(str(x) for x in extra[:5])}",
                    }
                )

        for field in prod.get("fields", []):
            if not isinstance(field, dict):
                continue
            fk = str(field.get("field_key") or "")
            val = field.get("value")
            unit = field.get("unit")
            if isinstance(val, (int, float)) and not isinstance(val, bool) and val > 0:
                norm_val = float(val)
                if isinstance(unit, str) and unit.strip():
                    u = unit.strip()
                    base_u = field_base_unit.setdefault(fk, u)
                    if u != base_u:
                        try:
                            norm_val = convert_to_standard(norm_val, u, base_u).standard_value
                        except UnitConversionError:
                            pass
                numeric_samples.setdefault(fk, []).append((idx, norm_val))
            elif isinstance(val, dict):
                v_min = val.get("min")
                v_max = val.get("max")
                if (
                    isinstance(v_min, (int, float))
                    and isinstance(v_max, (int, float))
                    and v_min > v_max
                ):
                    warnings_by_idx[idx].append(
                        {
                            "code": "INVALID_RANGE",
                            "field_key": fk,
                            "message": f"字段 {fk} 范围倒挂 (min={v_min} > max={v_max})",
                        }
                    )

    for fk, samples in numeric_samples.items():
        if len(samples) < 5:
            continue
        med = statistics.median(v for _, v in samples)
        if med <= 0:
            continue
        for idx, val in samples:
            if val >= med * 5.0 or val <= med / 5.0:
                warnings_by_idx[idx].append(
                    {
                        "code": "NUMERIC_OUTLIER",
                        "field_key": fk,
                        "value": val,
                        "batch_median": round(med, 4),
                        "message": f"字段 {fk} 数值 {val:g} 显著偏离同批次中位数 {med:g}，请放大原图核对",
                    }
                )

    return {idx: w for idx, w in warnings_by_idx.items() if w}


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

    audit_warnings = audit_candidate_batch(products)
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
        locator = dict(prod.get("source_locator") or {"type": source_type, "label": source_label})
        if idx in audit_warnings:
            locator["_review_warnings"] = audit_warnings[idx]
        cand = ImportCandidate(
            import_job_id=job.id,
            candidate_index=idx,
            display_name=prod["display_name"],
            model_code=prod.get("model_code"),
            fields_jsonb=fields_list,
            source_locator_jsonb=locator,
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
    telemetry.record("document_imported", {"file_type": source_type, "file_size_bucket": file_size_bucket(len(data)), "success": True})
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

    started = time.monotonic()
    parse_size = "unknown"
    try:
        if not job.source_storage_key:
            raise ValueError("ImportJob has no source_storage_key.")
        raw_bytes = storage.read_bytes(job.source_storage_key)
        parse_size = file_size_bucket(len(raw_bytes))

        if job.source_type == "csv":
            parsed = await asyncio.to_thread(parse_csv_bytes, raw_bytes, job.source_label)
        elif job.source_type == "xlsx":
            parsed = await asyncio.to_thread(parse_xlsx_bytes, raw_bytes)
        elif job.source_type == "pdf":
            parsed = await asyncio.to_thread(parse_pdf_bytes, raw_bytes, job.source_label)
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
        telemetry.record("document_parsed", {"file_type": job.source_type, "file_size_bucket": parse_size,
                         "duration_ms": (time.monotonic() - started) * 1000, "success": True})
    except Exception as exc:  # noqa: BLE001
        job.status = ImportJobStatus.FAILED.value
        job.retry_count += 1
        job.error_code = "PARSE_FAILED"
        job.error_detail = str(exc)
        await mark_task_failed(session, task.id, error_code="PARSE_FAILED", error_detail=str(exc))
        await session.flush()
        telemetry.record("document_parsed", {"file_type": job.source_type, "file_size_bucket": parse_size,
                         "duration_ms": (time.monotonic() - started) * 1000, "success": False})
        telemetry.record("core_error", {"error_code": "PARSE_FAILED", "component": "import"})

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
        select(ImportCandidate)
        .where(
            ImportCandidate.id == candidate_id,
            ImportCandidate.import_job_id == job_id,
        )
        .with_for_update()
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
        all_cands = list(
            (await session.scalars(select(ImportCandidate).where(ImportCandidate.import_job_id == job_id))).all()
        )
        if all(c.review_status != CandidateReviewStatus.PENDING.value for c in all_cands):
            has_published = any(c.target_product_id is not None for c in all_cands)
            job.status = (
                ImportJobStatus.PUBLISHED.value if has_published else ImportJobStatus.DELETED.value
            )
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


async def batch_review_import_candidates(
    session: AsyncSession,
    *,
    actor: ActorContext,
    job_id: uuid.UUID,
    publish_immediately: bool = True,
    skip_flagged: bool = True,
    reviewed_by: str = "admin",
) -> dict[str, Any]:
    """Approve and optionally publish all pending candidates in a batch (optionally skipping flagged ones)."""
    if actor.actor_type != "admin":
        raise DomainServiceError("SCOPE_DENIED", "Only admin can batch-review import candidates.", status_code=403)

    job = await session.get(ImportJob, job_id)
    if job is None:
        raise DomainServiceError("NOT_FOUND", "Import job not found.", status_code=404)

    all_cands = list(
        (
            await session.scalars(
                select(ImportCandidate)
                .where(ImportCandidate.import_job_id == job_id)
                .order_by(ImportCandidate.candidate_index.asc())
            )
        ).all()
    )
    computed_warnings = audit_candidate_batch(
        [
            {
                "display_name": c.display_name,
                "model_code": c.model_code,
                "confidence": c.confidence,
                "fields": c.fields_jsonb,
            }
            for c in all_cands
        ]
    )

    approved_count = 0
    skipped_flagged_count = 0
    failed_items: list[dict[str, Any]] = []
    for idx, cand in enumerate(all_cands):
        if cand.review_status != CandidateReviewStatus.PENDING.value:
            continue
        stored_warnings = (cand.source_locator_jsonb or {}).get("_review_warnings") or []
        warnings = stored_warnings or computed_warnings.get(idx, [])
        if skip_flagged and warnings:
            skipped_flagged_count += 1
            continue
        cand_id = str(cand.id)
        cand_name = cand.display_name
        try:
            async with session.begin_nested():
                await review_import_candidate(
                    session,
                    actor=actor,
                    job_id=job_id,
                    candidate_id=uuid.UUID(cand_id),
                    decision="approve",
                    publish_immediately=publish_immediately,
                    reviewed_by=reviewed_by,
                )
            approved_count += 1
        except DomainServiceError as exc:
            failed_items.append(
                {
                    "candidate_id": cand_id,
                    "display_name": cand_name,
                    "code": exc.code,
                    "message": exc.message,
                }
            )

    remaining_pending = await session.scalar(
        select(func.count()).select_from(ImportCandidate).where(
            ImportCandidate.import_job_id == job_id,
            ImportCandidate.review_status == CandidateReviewStatus.PENDING.value,
        )
    )
    return {
        "import_job_id": str(job.id),
        "approved_count": approved_count,
        "skipped_flagged_count": skipped_flagged_count,
        "failed_count": len(failed_items),
        "errors": failed_items[:20],
        "remaining_pending": remaining_pending,
        "job_status": job.status,
    }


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


async def purge_expired_import_sources(
    session: AsyncSession,
    *,
    storage: LocalFileStorage,
) -> int:
    """Purge raw import source files whose 30-day retention window has expired (completed jobs only)."""
    now = utcnow()
    expired_jobs = list(
        (
            await session.scalars(
                select(ImportJob).where(
                    ImportJob.source_storage_key.is_not(None),
                    ImportJob.retention_until.is_not(None),
                    ImportJob.retention_until < now,
                    ImportJob.status.in_(
                        [ImportJobStatus.PUBLISHED.value, ImportJobStatus.DELETED.value]
                    ),
                )
            )
        ).all()
    )
    purged = 0
    for job in expired_jobs:
        if job.source_storage_key:
            storage.delete(job.source_storage_key)
            job.source_storage_key = None
            job.status = ImportJobStatus.DELETED.value
            purged += 1
    if purged:
        await session.flush()
    return purged
