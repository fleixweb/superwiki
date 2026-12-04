from __future__ import annotations

import json
import uuid
from collections import defaultdict
from typing import Any

import jieba
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.application.errors import DomainServiceError
from superwiki_core.application.fields import list_latest_field_definitions
from superwiki_core.application.products import _extract_display_value, get_internal_only_field_keys
from superwiki_core.domain.enums import FieldValueType, ProductVersionStatus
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


def chunk_field_content(
    value: Any, *, header: str, value_type: str, max_chars: int = 600,
) -> list[str]:
    """Split at paragraph/row boundaries and repeat product, field and table context."""
    # Bound repeated metadata so unusually wide tables cannot reduce the body to one character.
    context = header
    if len(context) > 300:
        parts = header.split(" | ", 2)
        if len(parts) == 3 and len(parts[1]) <= 128:
            # Preserve the complete model so later visibility changes can remove it reliably.
            allowance = (300 - len(parts[1]) - 6) // 2
            context = " | ".join(
                part if index == 1 or len(part) <= allowance else part[:allowance - 3] + "..."
                for index, part in enumerate(parts)
            )
        else:
            allowance = (300 - 3 * (len(parts) - 1)) // len(parts)
            context = " | ".join(part if len(part) <= allowance else part[:allowance - 3] + "..."
                                 for part in parts)
    if value_type == FieldValueType.PARAMETER_TABLE.value and isinstance(value, dict):
        columns = value.get("columns", value.get("headers"))
        lines: list[str] = []
        if columns:
            column_text = json.dumps(columns, ensure_ascii=False)
            context += "\n" + (column_text if len(column_text) <= 160 else column_text[:157] + "...")
            if len(column_text) > 160:
                lines.append(f"columns: {column_text}")
        for key, val in value.items():
            if key in ("columns", "headers"):
                continue
            entries = val if isinstance(val, list) else [val]
            for entry in entries:
                rendered = entry if isinstance(entry, str) else json.dumps(entry, ensure_ascii=False)
                lines.append(f"{key}: {rendered}")
        text = "\n".join(lines)
    elif isinstance(value, dict):
        text = "\n".join(f"{locale}: {val}" for locale, val in value.items())
    else:
        text = str(value)
    budget = max(1, max_chars - len(context) - 1)
    pieces: list[str] = []
    for line in text.splitlines():
        while len(line) > budget:
            boundary = line.rfind(" ", budget // 2, budget + 1)
            boundary = boundary if boundary > 0 else budget
            pieces.append(line[:boundary])
            line = line[boundary:].lstrip()
        if line:
            pieces.append(line)
    chunks: list[str] = []
    body = ""
    for piece in pieces:
        combined = f"{body}\n{piece}" if body else piece
        if len(combined) > budget and body:
            chunks.append(f"{context}\n{body}")
            body = piece
        else:
            body = combined
    if body:
        chunks.append(f"{context}\n{body}")
    return chunks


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
    # Deactivate any prior active profiles before activating the target one
    prev_actives = list(
        (await session.scalars(select(EmbeddingProfile).where(EmbeddingProfile.is_active.is_(True)))).all()
    )
    for prev in prev_actives:
        if existing is None or prev.id != existing.id:
            prev.is_active = False

    if existing is not None:
        existing.is_active = True
        existing.status = "active"
        await session.flush()
        return existing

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
    internal_keys, _ = await get_internal_only_field_keys(session)

    # Load latest capabilities (ai_enabled / searchable / visibility) for all referenced field_keys
    definitions = await list_latest_field_definitions(session, include_deprecated=True)
    ai_disabled_keys = {definition.field_key for definition in definitions
                        if (definition.capabilities_jsonb or {}).get("ai_enabled") is False}

    grouped_lines: dict[str, list[str]] = defaultdict(list)
    grouped_struct: dict[str, dict[str, Any]] = defaultdict(dict)
    internal_lines: list[str] = []
    internal_struct: dict[str, Any] = {}
    fine_chunks: list[tuple[str, str, dict[str, Any], bool]] = []

    # Always generate an identity header block (omit model_code if marked internal_only)
    header_parts = [version.display_name]
    hidden_keys = internal_keys | ai_disabled_keys
    if version.model_code and "model_code" not in hidden_keys:
        header_parts.append(version.model_code)
    grouped_lines["identity"].append(" | ".join(header_parts))
    grouped_struct["identity"]["display_name"] = version.display_name
    if version.model_code and "model_code" not in hidden_keys:
        grouped_struct["identity"]["model_code"] = version.model_code

    for fv in fvs:
        # Never leak media/file asset URLs or raw references into search/embedding text blocks
        if fv.value_type in (FieldValueType.IMAGE.value, FieldValueType.FILE.value):
            continue
        meta = snapshot_fields.get(fv.field_key, {})
        group_key = meta.get("group_key", "attributes")
        val = _extract_display_value(fv)
        if val is None or val == "":
            continue
        label_map = meta.get("label_i18n", {})
        label = label_map.get("zh") or label_map.get("en") or fv.field_key
        unit_suffix = f" {fv.standard_unit}" if fv.standard_unit else ""
        line = f"{label}: {val}{unit_suffix}"
        is_internal = fv.field_key in hidden_keys
        if fv.value_type in (FieldValueType.LONG_TEXT.value, FieldValueType.PARAMETER_TABLE.value):
            context = f"{' | '.join(header_parts)} | {label} / {group_key}"
            chunks = chunk_field_content(val, header=context, value_type=fv.value_type)
            for content in chunks:
                fine_chunks.append((
                    "internal_only" if is_internal else group_key,
                    content, {fv.field_key: content.split("\n", 1)[-1]}, not is_internal,
                ))
            continue

        # Keep internal_only and ai_enabled=false fields out of public/AI embedding blocks
        if is_internal:
            internal_lines.append(line)
            internal_struct[fv.field_key] = val
            continue

        grouped_lines[group_key].append(line)
        grouped_struct[group_key][fv.field_key] = val

    created_blocks: list[KnowledgeBlock] = []
    ai_blocks: list[KnowledgeBlock] = []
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
        ai_blocks.append(blk)

    if internal_lines:
        int_content = "\n".join(internal_lines)
        int_blk = KnowledgeBlock(
            product_version_id=version.id,
            block_type="internal_only",
            language="multi",
            title=f"{version.display_name} - internal_only",
            content=int_content,
            structured_jsonb=internal_struct,
            search_tsv=func.to_tsvector("simple", tokenize_for_fts(int_content)),
            searchable=True,
            ai_enabled=False,
        )
        session.add(int_blk)
        created_blocks.append(int_blk)

    for block_type, content, structured, ai_enabled in fine_chunks:
        blk = KnowledgeBlock(
            product_version_id=version.id,
            block_type=block_type,
            language="multi",
            title=f"{version.display_name} - {block_type}"[:256],
            content=content,
            structured_jsonb=structured,
            search_tsv=func.to_tsvector("simple", tokenize_for_fts(content)),
            searchable=True,
            ai_enabled=ai_enabled,
        )
        session.add(blk)
        created_blocks.append(blk)
        if ai_enabled:
            ai_blocks.append(blk)

    await session.flush()

    if embedding_provider is not None and embedding_profile is not None and ai_blocks:
        vectors = await embedding_provider.embed_texts([b.content for b in ai_blocks])
        for blk, vec in zip(ai_blocks, vectors, strict=True):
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
