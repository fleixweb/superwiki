from __future__ import annotations

import logging
import re
import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.application.errors import DomainServiceError
from superwiki_core.application.fields import list_latest_field_definitions
from superwiki_core.application.indexing import tokenize_for_fts
from superwiki_core.application.products import (
    _extract_display_value,
    get_internal_only_field_keys,
    get_published_product_detail,
)
from superwiki_core.application.telemetry import telemetry_operation
from superwiki_core.domain.enums import FieldValueType, ProductVersionStatus, RelationStatus
from superwiki_core.domain.fields import NormalizedFieldValue, compare_field_values
from superwiki_core.domain.requirements import evaluate_conditions
from superwiki_core.infrastructure.db.models.product import (
    KnowledgeBlock,
    Product,
    ProductFieldValue,
    ProductRelation,
    ProductVersion,
)
from superwiki_core.infrastructure.db.models.retrieval import EmbeddingProfile, KnowledgeEmbedding
from superwiki_core.infrastructure.providers.embedding import EmbeddingProvider

logger = logging.getLogger("superwiki.retrieval")
RRF_K = 60.0
MIN_VECTOR_SIMILARITY = 0.20
_TS_CLEAN_RE = re.compile(r"[^\w\u4e00-\u9fff]+")
_CODE_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{2,}")
_GENERIC_QUERY_STOPWORDS = frozenset(
    {
        "搜",
        "搜索",
        "查",
        "查询",
        "找",
        "请问",
        "有",
        "有没有",
        "吗",
        "呢",
        "的",
        "了",
        "和",
        "与",
        "或",
        "产品",
        "型号",
        "参数",
        "规格",
        "材质",
        "重量",
        "尺寸",
        "价格",
        "品牌",
        "品类",
        "单位",
        "推荐",
        "介绍",
        "对比",
        "匹配",
        "search",
        "find",
        "model",
        "product",
        "spec",
        "specs",
        "the",
        "and",
        "for",
        "with",
    }
)


def _build_filtered_or_tsquery_expr(query: str) -> str:
    """Build a fallback OR tsquery excluding generic verbs/field labels.

    If the query contains explicit alphanumeric model/part codes (e.g. EX200, ZZZ999),
    restrict OR-fallback to those code tokens so non-existent codes never falsely match
    on generic Chinese words.
    """
    code_tokens = [_TS_CLEAN_RE.sub("", c).lower() for c in _CODE_TOKEN_RE.findall(query)]
    code_tokens = [c for c in dict.fromkeys(code_tokens) if c]
    if code_tokens:
        return " | ".join(code_tokens)

    tokens = tokenize_for_fts(query)
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in tokens.split():
        tok = _TS_CLEAN_RE.sub("", raw).lower()
        if not tok or len(tok) < 2 or tok in _GENERIC_QUERY_STOPWORDS or tok in seen:
            continue
        seen.add(tok)
        cleaned.append(tok)
    return " | ".join(cleaned)


def _to_normalized(fv: ProductFieldValue) -> NormalizedFieldValue:
    return NormalizedFieldValue(
        value_type=FieldValueType(fv.value_type),
        value_text=fv.value_text,
        value_num=fv.value_num,
        value_num_min=fv.value_num_min,
        value_num_max=fv.value_num_max,
        range_min_inclusive=fv.range_min_inclusive,
        range_max_inclusive=fv.range_max_inclusive,
        value_bool=fv.value_bool,
        value_date=fv.value_date,
        option_keys=fv.option_keys,
        display_unit=fv.display_unit,
        standard_unit=fv.standard_unit,
        locale_values=fv.locale_values_jsonb,
        structured_value=fv.structured_value_jsonb,
    )


def _sanitize_snippet_for_external(
    snippet: str,
    internal_labels: set[str],
    hidden_model_code: str | None = None,
) -> str:
    kept: list[str] = []
    for line in snippet.splitlines():
        stripped = line.strip()
        if any(stripped.startswith((f"{lbl}:", f"{lbl}：")) for lbl in internal_labels):
            continue
        if hidden_model_code and f"| {hidden_model_code}" in line:
            line = line.replace(f" | {hidden_model_code}", "").replace(f"| {hidden_model_code}", "")
        kept.append(line)
    return "\n".join(kept)


async def _load_version_facts(
    session: AsyncSession, version_ids: list[uuid.UUID], *, field_keys: set[str] | None = None,
) -> dict[uuid.UUID, dict[str, ProductFieldValue]]:
    facts: dict[uuid.UUID, dict[str, ProductFieldValue]] = defaultdict(dict)
    if version_ids:
        stmt = select(ProductFieldValue).where(ProductFieldValue.product_version_id.in_(version_ids))
        if field_keys is not None:
            stmt = stmt.where(ProductFieldValue.field_key.in_(field_keys))
        rows = await session.scalars(stmt)
        for row in rows:
            facts[row.product_version_id][row.field_key] = row
    return facts


def _validate_conditions(conditions: list[dict[str, Any]]) -> None:
    for condition in conditions:
        if not isinstance(condition, dict) or (
            not isinstance(condition.get("field_key"), str) or not condition["field_key"].strip()
        ):
            raise DomainServiceError("VALIDATION_ERROR", "Each filter requires a nonempty field_key.", status_code=422)
        if not isinstance(condition.get("op", "eq"), str):
            raise DomainServiceError("VALIDATION_ERROR", "Filter op must be a string.", status_code=422)
        unit = condition.get("unit")
        if unit is not None and not isinstance(unit, str):
            raise DomainServiceError("VALIDATION_ERROR", "Filter unit must be a string.", status_code=422)


def _search_snippet(content: str, query: str) -> str:
    if len(content) <= 300:
        return content
    terms = sorted({query.strip(), *tokenize_for_fts(query).split()}, key=len, reverse=True)
    for term in terms:
        if len(term) < 2 or term.casefold() in _GENERIC_QUERY_STOPWORDS:
            continue
        position = content.casefold().find(term.casefold())
        if position >= 250:
            header = content.splitlines()[0][:100]
            start = max(len(header), position - 40)
            return header + "\n" + content[start:start + 299 - len(header)]
    return content[:300]


def _block_preview(
    block: KnowledgeBlock, *, query: str, internal_labels: set[str],
    hidden_model_code: str | None = None,
) -> dict[str, str]:
    content = _sanitize_snippet_for_external(block.content, internal_labels, hidden_model_code)
    title = _sanitize_snippet_for_external(block.title or "", internal_labels, hidden_model_code)
    return {"title": title, "snippet": _search_snippet(content, query)}


def _field_evidence(
    version: ProductVersion, facts: dict[str, ProductFieldValue], *, query: str,
    filters: list[dict[str, Any]], restricted_keys: set[str], block_keys: set[str],
) -> list[dict[str, Any]]:
    metadata = (version.schema_snapshot_jsonb or {}).get("fields", {})
    filter_keys = {condition.get("field_key") for condition in filters}
    terms = {t.casefold() for t in tokenize_for_fts(query).split()
             if len(t) >= 2 and t.casefold() not in _GENERIC_QUERY_STOPWORDS}
    candidates = []
    for key, fact in facts.items():
        if key in restricted_keys or fact.value_type in ("image", "file"):
            continue
        value = _extract_display_value(fact)
        if value is None or value == "" or value == [] or value == {}:
            continue
        labels = metadata.get(key, {}).get("label_i18n", {})
        label = labels.get("zh") or labels.get("en") or key
        score = 100 * (key in filter_keys) + 10 * (key in block_keys)
        score += 30 * (key.casefold() in query.casefold() or any(
            text and text.casefold() in query.casefold() for text in labels.values()
        ))
        score += sum(term in str(value).casefold() for term in terms)
        entry = {"field_key": key, "label": label, "value": value,
                 "version_number": version.version_number}
        if fact.standard_unit:
            entry["unit"] = fact.standard_unit
        candidates.append((score, key, entry))
    candidates.sort(key=lambda row: (-row[0], row[1]))
    return [entry for _, _, entry in candidates[:8]]


@telemetry_operation("search_performed", "search")
async def unified_search(
    session: AsyncSession,
    *,
    query: str,
    strategy: str = "hybrid_default",
    top_k: int = 10,
    allowed_product_ids: set[uuid.UUID] | None = None,
    embedding_provider: EmbeddingProvider | None = None,
    embedding_profile_key: str | None = None,
    audience: str = "external",
    filters: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Unified hybrid search contract shared by Desktop Agent, Admin UI, and Widget.

    Strictly searches only currently published product versions; never returns drafts or archived versions.
    """
    _validate_conditions(filters or [])
    if audience not in ("external", "internal"):
        raise DomainServiceError("VALIDATION_ERROR", "Unknown search audience.", status_code=422)
    if (allowed_product_ids is not None and len(allowed_product_ids) == 0) or (
        not query.strip() and not filters
    ):
        return {"items": [], "total": 0, "strategy_used": strategy}

    conditions = filters or []
    definitions = await list_latest_field_definitions(session, include_deprecated=True)
    restricted_keys = {
        definition.field_key for definition in definitions
        if audience == "external" and (
            (definition.capabilities_jsonb or {}).get("visibility") == "internal_only"
            or (definition.capabilities_jsonb or {}).get("ai_enabled") is False
        )
    }
    internal_labels = {label for definition in definitions if definition.field_key in restricted_keys
                       for label in [definition.field_key, *(definition.label_i18n or {}).values()]
                       if label}
    rrf_scores: dict[uuid.UUID, float] = defaultdict(float)
    version_by_product: dict[uuid.UUID, ProductVersion] = {}
    matched_blocks_map: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    matched_block_keys: dict[uuid.UUID, set[str]] = defaultdict(set)
    filter_evaluations: dict[uuid.UUID, dict[str, Any]] = {}
    eligible_ids: set[uuid.UUID] | None = None
    facts_by_version: dict[uuid.UUID, dict[str, ProductFieldValue]] = {}
    query_codes = {code.casefold() for code in _CODE_TOKEN_RE.findall(query)}

    def _apply_scope(stmt: Any) -> Any:
        stmt = stmt.where(
            Product.is_deleted.is_(False),
            ProductVersion.status == ProductVersionStatus.PUBLISHED.value,
        )
        if allowed_product_ids is not None:
            stmt = stmt.where(Product.id.in_(allowed_product_ids))
        if eligible_ids is not None:
            stmt = stmt.where(Product.id.in_(eligible_ids))
        if "model_code" in restricted_keys and query_codes:
            stmt = stmt.where(func.lower(func.coalesce(ProductVersion.model_code, "")).not_in(query_codes))
        return stmt

    if conditions:
        versions = list((await session.scalars(_apply_scope(
            select(ProductVersion).join(Product, Product.current_published_version_id == ProductVersion.id)
        ))).all())
        facts_by_version = await _load_version_facts(
            session, [ver.id for ver in versions],
            field_keys={condition["field_key"] for condition in conditions} - restricted_keys,
        )
        eligible_ids = set()
        for ver in versions:
            evaluation = evaluate_conditions(
                {key: _to_normalized(fact) for key, fact in facts_by_version[ver.id].items()},
                conditions, restricted_keys=restricted_keys,
            )
            if evaluation["unmatched"]:
                continue
            eligible_ids.add(ver.product_id)
            filter_evaluations[ver.product_id] = evaluation
            if not query.strip():
                version_by_product[ver.product_id] = ver
                rrf_scores[ver.product_id] = 0.0
        if not eligible_ids:
            return {"items": [], "total": 0, "strategy_used": strategy}

    # Filters evaluate all facts first; never truncate away unknowns or known matches before ranking.
    candidate_limit = None if conditions else top_k * 3

    # 1. Full-text search via jieba tokenization + PG simple tsvector
    #    Try strict AND first for precision; fall back to stopword-filtered OR if 0 hits.
    if query.strip() and strategy in ("hybrid_default", "keyword_only"):
        tokens = tokenize_for_fts(query)
        fts_rows: list[Any] = []
        block_filters = [KnowledgeBlock.searchable.is_(True)]
        if audience == "external":
            block_filters.append(KnowledgeBlock.ai_enabled.is_(True))
            block_filters.append(KnowledgeBlock.block_type != "internal_only")
        explicit_codes = [token for token in _CODE_TOKEN_RE.findall(query)
                          if any(char.isalpha() for char in token)
                          and any(char.isdigit() for char in token)]
        if explicit_codes:
            block_filters.append(or_(*(
                KnowledgeBlock.content.op("~*")(
                    rf"(^|[^[:alnum:]_-]){re.escape(code)}([^[:alnum:]_-]|$)"
                ) for code in explicit_codes
            )))
        if tokens:
            ts_query = func.plainto_tsquery("simple", tokens)
            rank_expr = func.ts_rank_cd(KnowledgeBlock.search_tsv, ts_query)
            fts_stmt = _apply_scope(
                select(ProductVersion, KnowledgeBlock, rank_expr.label("fts_rank"))
                .join(Product, Product.current_published_version_id == ProductVersion.id)
                .join(KnowledgeBlock, KnowledgeBlock.product_version_id == ProductVersion.id)
                .where(
                    *block_filters,
                    KnowledgeBlock.search_tsv.op("@@")(ts_query),
                )
                .order_by(rank_expr.desc())
                .limit(candidate_limit)
            )
            fts_rows = list((await session.execute(fts_stmt)).all())

        if not fts_rows:
            or_expr = _build_filtered_or_tsquery_expr(query)
            if or_expr:
                or_ts_query = func.to_tsquery("simple", or_expr)
                or_rank_expr = func.ts_rank_cd(KnowledgeBlock.search_tsv, or_ts_query)
                or_stmt = _apply_scope(
                    select(ProductVersion, KnowledgeBlock, or_rank_expr.label("fts_rank"))
                    .join(Product, Product.current_published_version_id == ProductVersion.id)
                    .join(KnowledgeBlock, KnowledgeBlock.product_version_id == ProductVersion.id)
                    .where(
                        *block_filters,
                        KnowledgeBlock.search_tsv.op("@@")(or_ts_query),
                    )
                    .order_by(or_rank_expr.desc())
                    .limit(candidate_limit)
                )
                fts_rows = list((await session.execute(or_stmt)).all())

        seen_fts_prods: set[uuid.UUID] = set()
        rank_idx = 0
        for ver, blk, fts_rank in fts_rows:
            if restricted_keys.intersection(blk.structured_jsonb or {}):
                continue
            version_by_product[ver.product_id] = ver
            matched_block_keys[ver.product_id].update(blk.structured_jsonb or {})
            matched_blocks_map[ver.product_id].append(
                {
                    "block_id": str(blk.id),
                    "block_type": blk.block_type,
                    **_block_preview(
                        blk, query=query, internal_labels=internal_labels,
                        hidden_model_code=ver.model_code if "model_code" in restricted_keys else None,
                    ),
                    "source": "fts",
                    "score": float(fts_rank or 0.0),
                }
            )
            if ver.product_id not in seen_fts_prods:
                seen_fts_prods.add(ver.product_id)
                rank_idx += 1
                rrf_scores[ver.product_id] += 1.0 / (RRF_K + rank_idx)

        # 2. SKU / model_code / display_name substring match (accelerated by pg_trgm)
        raw_q = query.strip()
        if raw_q:
            patterns = [raw_q]
            for code_tok in _CODE_TOKEN_RE.findall(raw_q):
                pat = code_tok
                if pat not in patterns:
                    patterns.append(pat)
            trgm_conditions = []
            for pat in patterns:
                escaped = pat.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                pattern = f"%{escaped}%"
                if "model_code" not in restricted_keys:
                    trgm_conditions.append(ProductVersion.model_code.ilike(pattern, escape="\\"))
                trgm_conditions.append(ProductVersion.display_name.ilike(pattern, escape="\\"))
            trgm_stmt = _apply_scope(
                select(ProductVersion)
                .join(Product, Product.current_published_version_id == ProductVersion.id)
                .where(or_(*trgm_conditions))
                .limit(None if conditions else top_k * 2)
            )
            trgm_rows = list((await session.scalars(trgm_stmt)).all())
            for rank_idx, ver in enumerate(trgm_rows, start=1):
                version_by_product[ver.product_id] = ver
                rrf_scores[ver.product_id] += 1.2 / (RRF_K + rank_idx)

        # One-hop recall uses reviewed facts only; it never infers or creates an edge.
        relation_stmt = _apply_scope(
            select(ProductVersion, ProductRelation)
            .join(Product, Product.current_published_version_id == ProductVersion.id)
            .join(ProductRelation, ProductRelation.product_version_id == ProductVersion.id)
            .where(
                ProductRelation.status == RelationStatus.CONFIRMED.value,
                or_(func.lower(ProductRelation.subject_id).in_(query_codes | {query.strip().casefold()}),
                    func.lower(ProductRelation.object_id).in_(query_codes | {query.strip().casefold()}),
                    func.lower(ProductRelation.predicate).in_(query_codes | {query.strip().casefold()})),
            )
        )
        relation_rank = 0
        seen_relation_products: set[uuid.UUID] = set()
        for ver, relation in (await session.execute(relation_stmt)).all():
            if audience == "external" and (
                (relation.properties_jsonb or {}).get("visibility") == "internal_only"
                or ("model_code" in restricted_keys and ver.model_code in
                    (relation.subject_id, relation.object_id))
            ):
                continue
            version_by_product[ver.product_id] = ver
            if ver.product_id not in seen_relation_products:
                relation_rank += 1
                seen_relation_products.add(ver.product_id)
                rrf_scores[ver.product_id] += 1.0 / (RRF_K + relation_rank)

    # 3. Semantic search via pgvector cosine distance on active EmbeddingProfile
    if query.strip() and strategy in ("hybrid_default", "semantic_only") and embedding_provider is not None:
        active_profile = await session.scalar(
            select(EmbeddingProfile).where(EmbeddingProfile.is_active.is_(True)).limit(1)
        )
        profile_compatible = (
            active_profile is not None
            and active_profile.dimensions == embedding_provider.dimensions
            and (embedding_profile_key is None or active_profile.profile_key == embedding_profile_key)
        )
        if profile_compatible and active_profile is not None:
            try:
                q_vec = (await embedding_provider.embed_texts([query]))[0]
                dist_expr = KnowledgeEmbedding.embedding.cosine_distance(q_vec)
                vec_filters = [
                    KnowledgeEmbedding.profile_id == active_profile.id,
                    KnowledgeBlock.ai_enabled.is_(True),
                ]
                if audience == "external":
                    vec_filters.append(KnowledgeBlock.block_type != "internal_only")
                vec_stmt = _apply_scope(
                    select(ProductVersion, KnowledgeBlock, dist_expr.label("dist"))
                    .join(Product, Product.current_published_version_id == ProductVersion.id)
                    .join(KnowledgeEmbedding, KnowledgeEmbedding.product_version_id == ProductVersion.id)
                    .join(KnowledgeBlock, KnowledgeBlock.id == KnowledgeEmbedding.knowledge_block_id)
                    .where(*vec_filters)
                    .order_by(dist_expr.asc())
                    .limit(candidate_limit)
                )
                async with session.begin_nested():
                    vec_rows = (await session.execute(vec_stmt)).all()
            except Exception:
                logger.warning("Vector search failed; degrading gracefully to keyword results.", exc_info=True)
                vec_rows = []
            seen_vec_prods: set[uuid.UUID] = set()
            rank_idx = 0
            for ver, blk, dist in vec_rows:
                if restricted_keys.intersection(blk.structured_jsonb or {}):
                    continue
                sim = max(0.0, 1.0 - float(dist or 0.0))
                if sim < MIN_VECTOR_SIMILARITY:
                    continue
                version_by_product[ver.product_id] = ver
                matched_block_keys[ver.product_id].update(blk.structured_jsonb or {})
                matched_blocks_map[ver.product_id].append(
                    {
                        "block_id": str(blk.id),
                        "block_type": blk.block_type,
                        **_block_preview(
                            blk, query=query, internal_labels=internal_labels,
                            hidden_model_code=ver.model_code if "model_code" in restricted_keys else None,
                        ),
                        "source": "vector",
                        "score": round(sim, 4),
                    }
                )
                if ver.product_id not in seen_vec_prods:
                    seen_vec_prods.add(ver.product_id)
                    rank_idx += 1
                    rrf_scores[ver.product_id] += 1.0 / (RRF_K + rank_idx)

    code_tokens = {token.casefold() for token in _CODE_TOKEN_RE.findall(query)}
    ranked_ids = sorted(rrf_scores, key=lambda pid: (
        bool(filter_evaluations.get(pid, {}).get("unknown")),
        -("model_code" not in restricted_keys and
          (version_by_product[pid].model_code or "").casefold() in code_tokens),
        -rrf_scores[pid], str(pid),
    ))[:top_k]
    facts_by_version = await _load_version_facts(
        session, [version_by_product[pid].id for pid in ranked_ids]
    )

    items: list[dict[str, Any]] = []
    for pid in ranked_ids:
        ver = version_by_product[pid]
        rels = list(
            (
                await session.scalars(
                    select(ProductRelation).where(
                        ProductRelation.product_version_id == ver.id,
                        ProductRelation.status == RelationStatus.CONFIRMED.value,
                    )
                )
            ).all()
        )
        hide_model = "model_code" in restricted_keys
        blocks = matched_blocks_map[pid][:5]
        facts = facts_by_version[ver.id]
        gaps = list(filter_evaluations.get(pid, {}).get("unknown", []))
        gap_keys = {gap["field_key"] for gap in gaps}
        for definition in definitions:
            key = definition.field_key
            labels = [key, *(definition.label_i18n or {}).values()]
            requested = any(label and label.casefold() in query.casefold() for label in labels)
            fact = facts.get(key)
            value = _extract_display_value(fact) if fact is not None else None
            if requested and key not in gap_keys and (
                key in restricted_keys or value is None or value == "" or value == [] or value == {}
            ):
                gaps.append({"field_key": key, "reason": "Field is restricted from external access."
                             if key in restricted_keys else "Field not filled on this product."})
                gap_keys.add(key)
        items.append(
            {
                "product_id": str(pid),
                "product_version_id": str(ver.id),
                "version_number": ver.version_number,
                "display_name": ver.display_name,
                "model_code": None if hide_model else ver.model_code,
                "is_published": True,
                "score": round(rrf_scores[pid], 6),
                "strategy_used": strategy,
                "matched_fields": _field_evidence(
                    ver, facts, query=query, filters=conditions, restricted_keys=restricted_keys,
                    block_keys=matched_block_keys[pid],
                ),
                "filter_evaluation": {
                    "matched": filter_evaluations.get(pid, {}).get("matched", []),
                    "unknown": filter_evaluations.get(pid, {}).get("unknown", []),
                },
                "evidence_gaps": gaps,
                "matched_blocks": blocks,
                "matched_relations": [
                    {
                        "subject_id": r.subject_id,
                        "predicate": r.predicate,
                        "object_id": r.object_id,
                        "object_type": r.object_type,
                    }
                    for r in rels
                    if not (audience == "external" and (
                        (r.properties_jsonb or {}).get("visibility") == "internal_only"
                        or (hide_model and ver.model_code in (r.subject_id, r.object_id))
                    ))
                ],
                "unit_conversions": [],
            }
        )

    return {"items": items, "total": len(items), "strategy_used": strategy}


async def compare_published_products(
    session: AsyncSession,
    *,
    product_ids: list[uuid.UUID],
    field_keys: list[str] | None = None,
    audience: str = "external",
) -> dict[str, Any]:
    """Compare two or more published products with explicit unit conversion & missing semantics."""
    details = [
        await get_published_product_detail(session, product_id=pid, audience=audience)
        for pid in product_ids
    ]
    internal_keys: set[str] = set()
    if audience == "external":
        internal_keys, _ = await get_internal_only_field_keys(session)

    fv_by_product: dict[str, dict[str, NormalizedFieldValue]] = {}
    all_keys: set[str] = set()
    for detail in details:
        vid = uuid.UUID(detail["version_id"])
        fvs = list(
            (
                await session.scalars(
                    select(ProductFieldValue).where(ProductFieldValue.product_version_id == vid)
                )
            ).all()
        )
        fv_map = {
            fv.field_key: _to_normalized(fv)
            for fv in fvs
            if fv.field_key not in internal_keys
        }
        fv_by_product[detail["product_id"]] = fv_map
        all_keys.update(fv_map.keys())

    target_keys = (
        [k for k in field_keys if k not in internal_keys] if field_keys else sorted(all_keys)
    )
    matrix: list[dict[str, Any]] = []

    if len(details) >= 2:
        left_id = details[0]["product_id"]
        right_id = details[1]["product_id"]
        for key in target_keys:
            cmp = compare_field_values(
                fv_by_product[left_id].get(key),
                fv_by_product[right_id].get(key),
            )
            matrix.append({"field_key": key, **cmp})

    return {
        "products": [
            {
                "product_id": d["product_id"],
                "version_id": d["version_id"],
                "display_name": d["display_name"],
                "model_code": d["model_code"],
            }
            for d in details
        ],
        "comparison": matrix,
    }


async def match_customer_requirements(
    session: AsyncSession,
    *,
    conditions: list[dict[str, Any]],
    allowed_product_ids: set[uuid.UUID] | None = None,
    top_k: int = 10,
    audience: str = "external",
) -> dict[str, Any]:
    """Match published products against structured customer requirements.

    Explicitly separates matched / unmatched / unknown (missing field is never inferred as matched).
    """
    _validate_conditions(conditions)
    if allowed_product_ids is not None and len(allowed_product_ids) == 0:
        return {"items": [], "total": 0}

    internal_keys: set[str] = set()
    if audience == "external":
        internal_keys, _ = await get_internal_only_field_keys(session)

    stmt = (
        select(ProductVersion)
        .join(Product, Product.current_published_version_id == ProductVersion.id)
        .where(
            Product.is_deleted.is_(False),
            ProductVersion.status == ProductVersionStatus.PUBLISHED.value,
        )
    )
    if allowed_product_ids is not None:
        stmt = stmt.where(Product.id.in_(allowed_product_ids))

    versions = list((await session.scalars(stmt)).all())
    facts_by_version = await _load_version_facts(session, [ver.id for ver in versions])
    results: list[dict[str, Any]] = []

    for ver in versions:
        evaluation = evaluate_conditions(
            {key: _to_normalized(fact) for key, fact in facts_by_version[ver.id].items()},
            conditions, restricted_keys=internal_keys,
        )
        matched, unmatched, unknown = (evaluation[name] for name in ("matched", "unmatched", "unknown"))

        results.append(
            {
                "product_id": str(ver.product_id),
                "product_version_id": str(ver.id),
                "display_name": ver.display_name,
                "model_code": None if "model_code" in internal_keys else ver.model_code,
                "matched": matched,
                "unmatched": unmatched,
                "unknown": unknown,
                "match_score": len(matched) - len(unmatched) * 2,
            }
        )

    results.sort(key=lambda r: (r["match_score"], len(r["matched"])), reverse=True)
    return {"items": results[:top_k], "total": min(len(results), top_k)}
