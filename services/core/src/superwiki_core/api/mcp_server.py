from __future__ import annotations

import uuid
from typing import Any

from mcp.server.mcpserver import MCPServer
from sqlalchemy import select

from superwiki_core.application.assets import format_asset_ref, ingest_local_image_path
from superwiki_core.application.auth import ActorContext
from superwiki_core.application.fields import list_latest_field_definitions
from superwiki_core.application.importing import push_external_import_candidates
from superwiki_core.application.products import get_published_product_detail
from superwiki_core.application.proposals import create_change_proposal
from superwiki_core.application.retrieval import (
    compare_published_products,
    match_customer_requirements,
    unified_search,
)
from superwiki_core.application.workflows import run_preset_workflow
from superwiki_core.infrastructure.db.models.product import Product, ProductVersion
from superwiki_core.infrastructure.db.session import async_session_factory
from superwiki_core.infrastructure.providers.selector import get_embedding_selection
from superwiki_core.infrastructure.storage import LocalFileStorage

mcp = MCPServer("SuperWiki")


def _default_local_agent_actor() -> ActorContext:
    return ActorContext(
        actor_type="agent",
        allowed_scopes={"actions": ["read_products", "propose_changes", "push_import_candidates"]},
    )


@mcp.tool()
async def list_fields(include_deprecated: bool = False) -> list[dict[str, Any]]:
    """List active built-in and custom foreign-trade field definitions so AI agents can map extracted product specs accurately."""
    async with async_session_factory() as session:
        rows = await list_latest_field_definitions(session, include_deprecated=include_deprecated)
        return [
            {
                "field_key": r.field_key,
                "group_key": r.group_key,
                "value_type": r.value_type,
                "label_i18n": r.label_i18n,
                "standard_unit": r.standard_unit,
                "options": r.options_jsonb,
                "is_builtin": bool((r.capabilities_jsonb or {}).get("is_builtin", True)),
            }
            for r in rows
        ]


@mcp.tool()
async def search_products(query: str, strategy: str = "hybrid_default", top_k: int = 10) -> dict[str, Any]:
    """Search published SuperWiki products using unified hybrid retrieval."""
    async with async_session_factory() as session:
        return await unified_search(
            session,
            query=query,
            strategy=strategy,
            top_k=top_k,
            embedding_provider=get_embedding_selection().provider,
        )


@mcp.tool()
async def get_product(product_id: str, version_id: str | None = None) -> dict[str, Any]:
    """Get published product fields, schema snapshot, and metadata (accepts UUID or model_code; never exposes drafts)."""
    async with async_session_factory() as session:
        try:
            pid = uuid.UUID(product_id)
        except ValueError:
            matched_ver = await session.scalar(
                select(ProductVersion)
                .join(Product, Product.current_published_version_id == ProductVersion.id)
                .where(
                    Product.is_deleted.is_(False),
                    ProductVersion.model_code.ilike(product_id.strip()),
                )
                .limit(1)
            )
            if matched_ver is None:
                raise ValueError(f"Published product not found for id/model_code: {product_id}") from None
            pid = matched_ver.product_id
        vid = uuid.UUID(version_id) if version_id and version_id.strip() else None
        return await get_published_product_detail(
            session,
            product_id=pid,
            version_id=vid,
        )


@mcp.tool()
async def compare_products(product_ids: list[str], field_keys: list[str] | None = None) -> dict[str, Any]:
    """Compare published products with explicit unit conversion and missing-field semantics."""
    async with async_session_factory() as session:
        return await compare_published_products(
            session,
            product_ids=[uuid.UUID(pid) for pid in product_ids],
            field_keys=field_keys,
        )


@mcp.tool()
async def match_requirements(conditions: list[dict[str, Any]], top_k: int = 10) -> dict[str, Any]:
    """Match published products against customer requirements (matched/unmatched/unknown)."""
    async with async_session_factory() as session:
        return await match_customer_requirements(session, conditions=conditions, top_k=top_k)


@mcp.tool()
async def run_workflow(workflow_key: str, query: str, top_k: int = 5) -> dict[str, Any]:
    """Run a preset RAG workflow grounded strictly in published product knowledge."""
    actor = _default_local_agent_actor()
    async with async_session_factory() as session:
        res = await run_preset_workflow(
            session,
            actor=actor,
            workflow_key=workflow_key,
            query=query,
            top_k=top_k,
            embedding_provider=get_embedding_selection().provider,
        )
        await session.commit()
        return res


@mcp.tool()
async def upload_image_asset(
    file_path: str,
    role: str = "product_photo",
    caption: str | None = None,
) -> dict[str, Any]:
    """Ingest a local product image (e.g. PNG/JPEG/WebP, retouched white-background photo or catalog card) into SuperWiki media storage and return its asset_id and preview URL."""
    storage = LocalFileStorage()
    async with async_session_factory() as session:
        asset = await ingest_local_image_path(
            session,
            storage=storage,
            file_path=file_path,
            role=role,
            caption=caption,
        )
        await session.commit()
        return format_asset_ref(asset, role=role, caption=caption)


@mcp.tool()
async def push_import_candidates(
    source_label: str,
    products: list[dict[str, Any]],
    source_type: str = "codex_skill",
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Push structured product candidates (optionally with `images`: list of `{path|asset_id, role, caption}`) into admin review queue."""
    actor = _default_local_agent_actor()
    async with async_session_factory() as session:
        job, cands, created = await push_external_import_candidates(
            session,
            actor=actor,
            source_type=source_type,
            source_label=source_label,
            products=products,
            idempotency_key=idempotency_key,
        )
        await session.commit()
        return {
            "import_job_id": str(job.id),
            "status": job.status,
            "created_new": created,
            "candidate_ids": [str(c.id) for c in cands],
        }


@mcp.tool()
async def create_proposal(
    product_id: str,
    base_version_id: str,
    summary: str,
    proposed_changes: list[dict[str, Any]],
) -> dict[str, Any]:
    """Create an immutable product change proposal for admin review (cannot self-publish)."""
    actor = _default_local_agent_actor()
    async with async_session_factory() as session:
        prop = await create_change_proposal(
            session,
            actor=actor,
            product_id=uuid.UUID(product_id),
            base_version_id=uuid.UUID(base_version_id),
            summary=summary,
            proposed_changes=proposed_changes,
        )
        await session.commit()
        return {
            "proposal_id": str(prop.id),
            "content_hash": prop.content_hash,
            "status": prop.status,
            "diff_preview": prop.diff_preview_jsonb,
        }


if __name__ == "__main__":
    mcp.run()
