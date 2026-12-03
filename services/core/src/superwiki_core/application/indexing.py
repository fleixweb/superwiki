from __future__ import annotations

import uuid
from collections import defaultdict
from typing import Any

import jieba
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.application.errors import DomainServiceError
from superwiki_core.application.products import _extract_display_value
from superwiki_core.domain.enums import ProductVersionStatus
from superwiki_core.infrastructure.db.models.product import (
    KnowledgeBlock,
    Product,
    ProductFieldValue,
    ProductVersion,
)
from superwiki_core.infrastructure.db.models.retrieval import EmbeddingProfile, KnowledgeEmbedding
from superwiki_core.infrastructure.providers.embedding import EmbeddingProvider


def tokenize_for_fts(text: str) -> str:
    """Apply jieba search tokenization while preserving original alphanumeric model codes."""
    if not text or not text.strip():
        return ""
    tokens = [tok.strip() for tok in jieba.cut_for_search(text) if tok.strip()]
    return " ".join(tokens)


async def ensure_active_embedding_profile(
    session: AsyncSession,
    *,
    profile_key: str,
    provider: str,
    model_name: str,
    dimensions: int,
) -> EmbeddingProfile:
    existing = await session.scalar(
        select(EmbeddingProfile).where(EmbeddingProfile.profile_key == profile_key)
    )
    if existing is not None:
        return existing

    # Deactivate any prior active profiles before activating the new one
    prev_actives = list(
        (await session.scalars(select(EmbeddingProfile).where(EmbeddingProfile.is_active.is_(True)))).all()
    )
    for prev in prev_actives:
        prev.is_active = False

    profile = EmbeddingProfile(
        profile_key=profile_key,
        provider=provider,
        model_name=model_name,
        dimensions=dimensions,
        status="active",
        is_active=True,
    )
    session.add(profile)
    await session.flush()
    return profile


async def rebuild_product_version_index(
    session: AsyncSession,
    *,
    product_version_id: uuid.UUID,
    embedding_provider: EmbeddingProvider | None = None,
    embedding_profile: EmbeddingProfile | None = None,
) -> list[KnowledgeBlock]:
    """Rebuild KnowledgeBlocks, jieba FTS tsvectors, and optional pgvector embeddings.

    Strictly refuses non-published versions so drafts/archived versions never leak into indexes.
    """
    version = await session.get(ProductVersion, product_version_id)
    if version is None:
        raise DomainServiceError("NOT_FOUND", "Product version not found.", status_code=404)
    if version.status != ProductVersionStatus.PUBLISHED.value:
        raise DomainServiceError(
            "INDEX_REJECTED_NON_PUBLISHED",
            f"Only published product versions may be indexed (status: {version.status}).",
            status_code=409,
        )

    # Clear prior derived blocks & embeddings for this version
    await session.execute(
        delete(KnowledgeBlock).where(KnowledgeBlock.product_version_id == version.id)
    )
    await session.flush()

    fvs = list(
        (
            await session.scalars(
                select(ProductFieldValue).where(ProductFieldValue.product_version_id == version.id)
            )
        ).all()
    )
    snapshot_fields: dict[str, Any] = (version.schema_snapshot_jsonb or {}).get("fields", {})

    grouped_lines: dict[str, list[str]] = defaultdict(list)
    grouped_struct: dict[str, dict[str, Any]] = defaultdict(dict)

    # Always generate an identity header block
    header_parts = [version.display_name]
    if version.model_code:
        header_parts.append(version.model_code)
    grouped_lines["identity"].append(" | ".join(header_parts))
    grouped_struct["identity"]["display_name"] = version.display_name
    if version.model_code:
        grouped_struct["identity"]["model_code"] = version.model_code

    for fv in fvs:
        meta = snapshot_fields.get(fv.field_key, {})
        group_key = meta.get("group_key", "attributes")
        val = _extract_display_value(fv)
        if val is None or val == "":
            continue
        label_map = meta.get("label_i18n", {})
        label = label_map.get("zh") or label_map.get("en") or fv.field_key
        unit_suffix = f" {fv.standard_unit}" if fv.standard_unit else ""
        grouped_lines[group_key].append(f"{label}: {val}{unit_suffix}")
        grouped_struct[group_key][fv.field_key] = val

    created_blocks: list[KnowledgeBlock] = []
    for block_type, lines in grouped_lines.items():
        content = "\n".join(lines)
        fts_tokens = tokenize_for_fts(content)
        blk = KnowledgeBlock(
            product_version_id=version.id,
            block_type=block_type,
            language="multi",
            title=f"{version.display_name} - {block_type}",
            content=content,
            structured_jsonb=grouped_struct[block_type],
            search_tsv=func.to_tsvector("simple", fts_tokens),
            searchable=True,
            ai_enabled=True,
        )
        session.add(blk)
        created_blocks.append(blk)

    await session.flush()

    if embedding_provider is not None and embedding_profile is not None and created_blocks:
        vectors = await embedding_provider.embed_texts([b.content for b in created_blocks])
        for blk, vec in zip(created_blocks, vectors, strict=True):
            session.add(
                KnowledgeEmbedding(
                    profile_id=embedding_profile.id,
                    product_id=version.product_id,
                    product_version_id=version.id,
                    knowledge_block_id=blk.id,
                    embedding=vec,
                )
            )
        await session.flush()

    return created_blocks


async def rebuild_all_published_indexes(
    session: AsyncSession,
    *,
    embedding_provider: EmbeddingProvider | None = None,
    embedding_profile: EmbeddingProfile | None = None,
) -> int:
    """Rebuild derived indexes from PostgreSQL source-of-truth for all published products."""
    published_versions = list(
        (
            await session.scalars(
                select(ProductVersion)
                .join(Product, Product.current_published_version_id == ProductVersion.id)
                .where(
                    Product.is_deleted.is_(False),
                    ProductVersion.status == ProductVersionStatus.PUBLISHED.value,
                )
            )
        ).all()
    )
    count = 0
    for ver in published_versions:
        await rebuild_product_version_index(
            session,
            product_version_id=ver.id,
            embedding_provider=embedding_provider,
            embedding_profile=embedding_profile,
        )
        count += 1
    return count
