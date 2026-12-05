from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from typing import Any

from mcp.server.mcpserver import MCPServer
from sqlalchemy import select

from superwiki_core.application.assets import format_asset_ref, ingest_local_image_path
from superwiki_core.application.auth import ActorContext
from superwiki_core.application.fields import (
    create_field_definition,
    get_latest_field_definition,
    list_latest_field_definitions,
)
from superwiki_core.application.importing import push_external_import_candidates
from superwiki_core.application.products import get_published_product_detail
from superwiki_core.application.proposals import create_change_proposal
from superwiki_core.application.retrieval import (
    compare_published_products,
    match_customer_requirements,
    unified_search,
)
from superwiki_core.application.telemetry import telemetry
from superwiki_core.application.workflows import run_preset_workflow
from superwiki_core.domain.enums import FieldGroup, FieldValueType
from superwiki_core.infrastructure.db.models.product import (
    Product,
    ProductFieldValue,
    ProductVersion,
)
from superwiki_core.infrastructure.db.session import async_session_factory
from superwiki_core.infrastructure.providers.selector import get_embedding_selection
from superwiki_core.infrastructure.storage import LocalFileStorage

_MCP_INSTRUCTIONS = (
    "SuperWiki is the user's open-world structured foreign-trade product knowledge base. "
    "Follow these rules automatically so the user never has to specify tool names: "
    "(1) To attach or add a local image (including quoted Windows paths like C:\\...\\a.png) to an existing product by model_code or product_id, call `attach_product_image` in one step. "
    "(2) High-precision catalog import: call `list_fields` first as a full anti-omission checklist; if the user's catalog contains important category-specific attributes not covered by `list_fields`, call `create_custom_field` first. For dense scanned PDF tables, do NOT blindly trust single-pass local OCR (e.g. Tesseract) on critical identifier or numeric columns—crop & zoom original images for multimodal visual verification; leave unreadable cells blank and record them in `uncertain_fields` / `review_flags` instead of guessing. When `push_import_candidates` returns `warnings` (such as numeric outliers or duplicates), zoom in on the source image to verify those flagged rows before telling the user the batch is ready. "
    "(3) Visibility & anti-bypass: `search_products` and `get_product` default to `audience='external'`, which physically hides all `internal_only` fields (e.g. factory names, supplier codes, cost prices) and raw `catalog_card` images. Keep `audience='external'` for customer emails/quotes; pass `audience='internal'` ONLY when the user explicitly asks for internal sourcing/supplier lookup. "
    "(4) Open-world unknown handling: never fabricate `unknown` or `missing` fields in external customer replies (state what needs confirmation). However, when advising the user internally about missing specs, proactively research how the same category/industry typically specifies or handles them (with citations), clearly label your suggestions as '行业参考建议（非本产品已确认事实）', and offer to submit a `create_proposal` if the user approves. "
    "All writes create reviewable proposals or import candidates; remind the user to click Confirm in the SuperWiki UI to publish."
)

@asynccontextmanager
async def _mcp_lifespan(_server):
    await telemetry.started("mcp_connected")
    try:
        yield {}
    finally:
        await telemetry.close()


mcp = MCPServer("SuperWiki", instructions=_MCP_INSTRUCTIONS, lifespan=_mcp_lifespan)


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
async def create_custom_field(
    field_key: str,
    label_zh: str,
    label_en: str = "",
    group_key: str = "specs_performance",
    value_type: str = "text",
    standard_unit: str | None = None,
    description: str = "",
) -> dict[str, Any]:
    """Create a category-specific custom field when a user's product catalog has important attributes not covered by the 53 built-in fields (idempotent if field_key already exists)."""
    async with async_session_factory() as session:
        existing = await get_latest_field_definition(session, field_key)
        if existing is not None:
            return {
                "created": False,
                "field_key": existing.field_key,
                "group_key": existing.group_key,
                "value_type": existing.value_type,
                "label_i18n": existing.label_i18n,
            }
        fd = await create_field_definition(
            session,
            actor=ActorContext(actor_type="admin"),
            field_key=field_key.strip(),
            group_key=FieldGroup(group_key),
            value_type=FieldValueType(value_type),
            label_i18n={"zh": label_zh.strip(), "en": (label_en or field_key).strip()},
            description_i18n={"zh": description.strip()} if description.strip() else {},
            standard_unit=standard_unit.strip() if standard_unit else None,
            capabilities={"is_builtin": False},
        )
        await session.commit()
        return {
            "created": True,
            "field_key": fd.field_key,
            "group_key": fd.group_key,
            "value_type": fd.value_type,
            "label_i18n": fd.label_i18n,
        }


@mcp.tool()
async def search_products(
    query: str = "",
    strategy: str = "hybrid_default",
    top_k: int = 10,
    audience: str = "external",
    filters: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Search published SuperWiki products. Defaults to audience='external' (hides internal_only fields); pass audience='internal' only for internal sourcing lookup."""
    sel = get_embedding_selection()
    async with async_session_factory() as session:
        return await unified_search(
            session,
            query=query,
            strategy=strategy,
            top_k=top_k,
            embedding_provider=sel.provider,
            embedding_profile_key=sel.profile_key,
            audience=audience,
            filters=filters,
        )


@mcp.tool()
async def get_product(
    product_id: str,
    version_id: str | None = None,
    audience: str = "external",
) -> dict[str, Any]:
    """Get published product fields, schema snapshot, and metadata (accepts UUID or model_code; defaults to audience='external' hiding internal_only fields and catalog_card images)."""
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
            audience=audience,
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
async def run_workflow(
    workflow_key: str, query: str, top_k: int = 5,
    filters: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run a preset RAG workflow grounded strictly in published product knowledge."""
    actor = _default_local_agent_actor()
    sel = get_embedding_selection()
    async with async_session_factory() as session:
        res = await run_preset_workflow(
            session,
            actor=actor,
            workflow_key=workflow_key,
            query=query,
            filters=filters,
            top_k=top_k,
            embedding_provider=sel.provider,
            embedding_profile_key=sel.profile_key,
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
async def attach_product_image(
    model_or_product_id: str,
    file_path: str,
    role: str = "product_photo",
    caption: str | None = None,
) -> dict[str, Any]:
    """One-step tool to attach a local image (supports Windows paths like C:\\...\\img.png and WSL paths) to an existing published product by model_code or UUID, creating a reviewable change proposal."""
    actor = _default_local_agent_actor()
    storage = LocalFileStorage()
    async with async_session_factory() as session:
        try:
            pid = uuid.UUID(model_or_product_id.strip())
            ver = await session.scalar(
                select(ProductVersion)
                .join(Product, Product.current_published_version_id == ProductVersion.id)
                .where(Product.id == pid, Product.is_deleted.is_(False))
                .limit(1)
            )
        except ValueError:
            ver = await session.scalar(
                select(ProductVersion)
                .join(Product, Product.current_published_version_id == ProductVersion.id)
                .where(
                    Product.is_deleted.is_(False),
                    ProductVersion.model_code.ilike(model_or_product_id.strip()),
                )
                .limit(1)
            )
        if ver is None:
            raise ValueError(f"Published product not found for: {model_or_product_id}")

        asset = await ingest_local_image_path(
            session,
            storage=storage,
            file_path=file_path,
            role=role,
            caption=caption,
        )
        new_ref = format_asset_ref(asset, role=role, caption=caption)

        existing_fv = await session.scalar(
            select(ProductFieldValue).where(
                ProductFieldValue.product_version_id == ver.id,
                ProductFieldValue.field_key == "images",
            )
        )
        existing_items: list[dict[str, Any]] = []
        if existing_fv is not None and isinstance(existing_fv.structured_value_jsonb, dict):
            raw_items = existing_fv.structured_value_jsonb.get("items")
            if isinstance(raw_items, list):
                existing_items = [it for it in raw_items if isinstance(it, dict) and it.get("asset_id")]
            elif existing_fv.structured_value_jsonb.get("asset_id"):
                existing_items = [existing_fv.structured_value_jsonb]

        all_items = [*existing_items, new_ref]
        images_value = {"asset_id": all_items[0]["asset_id"], "items": all_items}

        prop = await create_change_proposal(
            session,
            actor=actor,
            product_id=ver.product_id,
            base_version_id=ver.id,
            summary=f"Attach image ({role}) to {ver.model_code or ver.display_name}",
            proposed_changes=[{"field_key": "images", "action": "set", "value": images_value}],
        )
        await session.commit()
        return {
            "proposal_id": str(prop.id),
            "status": prop.status,
            "product_id": str(ver.product_id),
            "model_code": ver.model_code,
            "display_name": ver.display_name,
            "image": new_ref,
            "total_images_after_confirm": len(all_items),
            "next_step": "请在 SuperWiki「Agent 提案 & MCP」页面点击确认发布，图片即刻生效。",
        }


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
        flagged = []
        for idx, c in enumerate(cands):
            warns = (c.source_locator_jsonb or {}).get("_review_warnings") or []
            if warns:
                flagged.append(
                    {
                        "candidate_index": idx,
                        "display_name": c.display_name,
                        "model_code": c.model_code,
                        "warnings": warns,
                    }
                )
        return {
            "import_job_id": str(job.id),
            "status": job.status,
            "created_new": created,
            "candidate_count": len(cands),
            "flagged_count": len(flagged),
            "warnings": flagged[:30],
            "candidate_ids": [str(c.id) for c in cands],
            "next_step": (
                "发现异常/待复核告警，请先放大原图核对 warnings 中的条目后再通知用户审核。"
                if flagged
                else "批次体检通过，无异常告警，可在 SuperWiki 审核台一键确认发布。"
            ),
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
