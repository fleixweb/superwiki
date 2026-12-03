from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.domain.enums import TaskStatus
from superwiki_core.infrastructure.db.base import utcnow
from superwiki_core.infrastructure.db.models.importing import AsyncTask


async def enqueue_task(
    session: AsyncSession,
    *,
    task_type: str,
    payload: dict[str, Any],
    idempotency_key: str | None = None,
    max_attempts: int = 3,
) -> tuple[AsyncTask, bool]:
    """Idempotently enqueue an async task in PostgreSQL.

    Returns (AsyncTask, created_new).
    """
    if idempotency_key:
        existing = await session.scalar(
            select(AsyncTask).where(AsyncTask.idempotency_key == idempotency_key)
        )
        if existing is not None:
            return existing, False

    task = AsyncTask(
        task_type=task_type,
        idempotency_key=idempotency_key,
        status=TaskStatus.QUEUED.value,
        payload_jsonb=payload,
        progress=0,
        attempt=0,
        max_attempts=max_attempts,
        next_run_at=utcnow(),
    )
    session.add(task)
    await session.flush()
    return task, True


async def claim_next_task(
    session: AsyncSession,
    *,
    worker_id: str,
    task_types: list[str] | None = None,
    lease_seconds: int = 300,
) -> AsyncTask | None:
    """Concurrently claim one runnable task using FOR UPDATE SKIP LOCKED.

    Automatically reclaims tasks whose running lease has expired.
    """
    now = utcnow()
    claimable = or_(
        and_(AsyncTask.status == TaskStatus.QUEUED.value, AsyncTask.next_run_at <= now),
        and_(
            AsyncTask.status == TaskStatus.RUNNING.value,
            AsyncTask.lease_expires_at.is_not(None),
            AsyncTask.lease_expires_at <= now,
        ),
    )
    stmt = (
        select(AsyncTask)
        .where(claimable)
        .order_by(AsyncTask.next_run_at.asc(), AsyncTask.created_at.asc())
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if task_types:
        stmt = stmt.where(AsyncTask.task_type.in_(task_types))

    task = await session.scalar(stmt)
    if task is None:
        return None

    task.status = TaskStatus.RUNNING.value
    task.worker_id = worker_id
    task.attempt += 1
    task.started_at = now
    task.lease_expires_at = now + timedelta(seconds=lease_seconds)
    await session.flush()
    return task


async def mark_task_succeeded(
    session: AsyncSession,
    task_id: uuid.UUID,
    *,
    result: dict[str, Any] | None = None,
) -> AsyncTask | None:
    task = await session.get(AsyncTask, task_id)
    if task is None:
        return None
    task.status = TaskStatus.SUCCEEDED.value
    task.progress = 100
    task.result_jsonb = result or {}
    task.lease_expires_at = None
    task.finished_at = utcnow()
    await session.flush()
    return task


async def mark_task_failed(
    session: AsyncSession,
    task_id: uuid.UUID,
    *,
    error_code: str,
    error_detail: str,
    retry_delay_seconds: int = 10,
) -> AsyncTask | None:
    task = await session.get(AsyncTask, task_id)
    if task is None:
        return None
    task.error_code = error_code
    task.error_detail = error_detail
    task.lease_expires_at = None

    if task.attempt < task.max_attempts:
        task.status = TaskStatus.QUEUED.value
        task.next_run_at = utcnow() + timedelta(seconds=retry_delay_seconds * task.attempt)
    else:
        task.status = TaskStatus.FAILED.value
        task.finished_at = utcnow()
    await session.flush()
    return task


async def cancel_task(session: AsyncSession, task_id: uuid.UUID) -> AsyncTask | None:
    task = await session.get(AsyncTask, task_id)
    if task is None:
        return None
    if task.status in (TaskStatus.SUCCEEDED.value, TaskStatus.CANCELLED.value):
        return task
    task.status = TaskStatus.CANCELLED.value
    task.lease_expires_at = None
    task.finished_at = utcnow()
    await session.flush()
    return task
