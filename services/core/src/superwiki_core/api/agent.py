from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.api.deps import require_agent_actor
from superwiki_core.application.auth import ActorContext
from superwiki_core.application.errors import DomainServiceError
from superwiki_core.application.importing import push_external_import_candidates
from superwiki_core.application.products import get_published_product_detail
from superwiki_core.application.proposals import create_change_proposal
from superwiki_core.application.retrieval import (
    compare_published_products,
    match_customer_requirements,
    unified_search,
)
from superwiki_core.application.workflows import run_preset_workflow
from superwiki_core.infrastructure.db.session import get_db_session
from superwiki_core.infrastructure.providers.selector import get_embedding_selection

router = APIRouter(prefix="/api/v1/agent", tags=["Agent"])


class ProposalCreatePayload(BaseModel):
    product_id: uuid.UUID
    base_version_id: uuid.UUID
    summary: str
    proposed_changes: list[dict[str, Any]]


class ImportCandidatePushPayload(BaseModel):
    source_type: str = "codex_skill"
    source_label: str
    products: list[dict[str, Any]] = Field(min_length=1)


class SearchPayload(BaseModel):
    query: str = ""
    strategy: str = "hybrid_default"
    top_k: int = Field(default=10, ge=1, le=50)
    filters: list[dict[str, Any]] | None = None


class ComparePayload(BaseModel):
    product_ids: list[uuid.UUID] = Field(min_length=2)
    field_keys: list[str] | None = None


class MatchPayload(BaseModel):
    conditions: list[dict[str, Any]] = Field(min_length=1)
    top_k: int = Field(default=10, ge=1, le=50)


class WorkflowRunPayload(BaseModel):
    query: str
    top_k: int = Field(default=5, ge=1, le=20)
    filters: list[dict[str, Any]] | None = None


def _require_read_scope(actor: ActorContext) -> set[uuid.UUID] | None:
    if not actor.can_perform("read_products"):
        raise DomainServiceError(
            "SCOPE_DENIED",
            "Agent credential lacks 'read_products' scope.",
            status_code=403,
        )
    raw_ids = actor.allowed_scopes.get("product_ids")
    if raw_ids is None:
        return None
    allowed: set[uuid.UUID] = set()
    for pid in raw_ids:
        try:
            allowed.add(uuid.UUID(str(pid)))
        except ValueError:
            continue
    return allowed


@router.get("/products/{product_id}")
async def get_published_product(
    product_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_agent_actor)],
    version_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    allowed_ids = _require_read_scope(actor)
    if allowed_ids is not None and product_id not in allowed_ids:
        raise DomainServiceError("SCOPE_DENIED", "Product is outside credential scope.", status_code=403)
    return await get_published_product_detail(
        session,
        product_id=product_id,
        version_id=version_id,
    )


@router.post("/import-candidates", status_code=201)
async def push_import_candidates(
    payload: ImportCandidatePushPayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_agent_actor)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> dict[str, Any]:
    job, candidates, created = await push_external_import_candidates(
        session,
        actor=actor,
        source_type=payload.source_type,
        source_label=payload.source_label,
        products=payload.products,
        idempotency_key=idempotency_key,
    )
    await session.commit()
    return {
        "import_job_id": str(job.id),
        "status": job.status,
        "created_new": created,
        "candidate_ids": [str(c.id) for c in candidates],
    }


@router.post("/proposals", status_code=201)
async def submit_proposal(
    payload: ProposalCreatePayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_agent_actor)],
) -> dict[str, Any]:
    if not actor.check_product_scope(payload.product_id):
        raise DomainServiceError("SCOPE_DENIED", "Product is outside credential scope.", status_code=403)
    proposal = await create_change_proposal(
        session,
        actor=actor,
        product_id=payload.product_id,
        base_version_id=payload.base_version_id,
        summary=payload.summary,
        proposed_changes=payload.proposed_changes,
    )
    await session.commit()
    return {
        "proposal_id": str(proposal.id),
        "product_id": str(proposal.product_id),
        "base_version_id": str(proposal.base_version_id),
        "content_hash": proposal.content_hash,
        "status": proposal.status,
        "diff_preview": proposal.diff_preview_jsonb,
    }


@router.post("/search")
async def search_products_endpoint(
    payload: SearchPayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_agent_actor)],
) -> dict[str, Any]:
    allowed_ids = _require_read_scope(actor)
    sel = get_embedding_selection()
    return await unified_search(
        session,
        query=payload.query,
        strategy=payload.strategy,
        filters=payload.filters,
        top_k=payload.top_k,
        allowed_product_ids=allowed_ids,
        embedding_provider=sel.provider,
        embedding_profile_key=sel.profile_key,
    )


@router.post("/compare")
async def compare_products_endpoint(
    payload: ComparePayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_agent_actor)],
) -> dict[str, Any]:
    allowed_ids = _require_read_scope(actor)
    if allowed_ids is not None and any(pid not in allowed_ids for pid in payload.product_ids):
        raise DomainServiceError("SCOPE_DENIED", "One or more products are outside credential scope.", status_code=403)
    return await compare_published_products(
        session,
        product_ids=payload.product_ids,
        field_keys=payload.field_keys,
    )


@router.post("/match")
async def match_products_endpoint(
    payload: MatchPayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_agent_actor)],
) -> dict[str, Any]:
    allowed_ids = _require_read_scope(actor)
    return await match_customer_requirements(
        session,
        conditions=payload.conditions,
        allowed_product_ids=allowed_ids,
        top_k=payload.top_k,
    )


@router.post("/workflows/{workflow_key}/run")
async def run_workflow_endpoint(
    workflow_key: str,
    payload: WorkflowRunPayload,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    actor: Annotated[ActorContext, Depends(require_agent_actor)],
) -> dict[str, Any]:
    allowed_ids = _require_read_scope(actor)
    sel = get_embedding_selection()
    res = await run_preset_workflow(
        session,
        actor=actor,
        workflow_key=workflow_key,
        query=payload.query,
        filters=payload.filters,
        allowed_product_ids=allowed_ids,
        top_k=payload.top_k,
        embedding_provider=sel.provider,
        embedding_profile_key=sel.profile_key,
    )
    await session.commit()
    return res
