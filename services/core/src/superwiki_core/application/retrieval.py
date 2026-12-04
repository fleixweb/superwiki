from __future__ import annotations

import logging
import re
import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.application.indexing import tokenize_for_fts
from superwiki_core.application.products import (
    get_internal_only_field_keys,
    get_published_product_detail,
)
from superwiki_core.domain.enums import FieldValueType, ProductVersionStatus, RelationStatus
from superwiki_core.domain.fields import NormalizedFieldValue, compare_field_values
from superwiki_core.domain.units import UnitConversionError, convert_to_standard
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
) -> dict[str, Any]:
    """Unified hybrid search contract shared by Desktop Agent, Admin UI, and Widget.

    Strictly searches only currently published product versions; never returns drafts or archived versions.
    """
    if allowed_product_ids is not None and len(allowed_product_ids) == 0:
        return {"items": [], "total": 0, "strategy_used": strategy}

    rrf_scores: dict[uuid.UUID, float] = defaultdict(float)
    version_by_product: dict[uuid.UUID, ProductVersion] = {}
    matched_blocks_map: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)

    def _apply_scope(stmt: Any) -> Any:
        stmt = stmt.where(
            Product.is_deleted.is_(False),
            ProductVersion.status == ProductVersionStatus.PUBLISHED.value,
        )
        if allowed_product_ids is not None:
            stmt = stmt.where(Product.id.in_(allowed_product_ids))
        return stmt

    # 1. Full-text search via jieba tokenization + PG simple tsvector
    #    Try strict AND first for precision; fall back to stopword-filtered OR if 0 hits.
    if strategy in ("hybrid_default", "keyword_only"):
        tokens = tokenize_for_fts(query)
        fts_rows: list[Any] = []
        block_filters = [KnowledgeBlock.searchable.is_(True)]
        if audience == "external":
            block_filters.append(KnowledgeBlock.ai_enabled.is_(True))
            block_filters.append(KnowledgeBlock.block_type != "internal_only")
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
                .limit(top_k * 3)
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
                    .limit(top_k * 3)
                )
                fts_rows = list((await session.execute(or_stmt)).all())

        seen_fts_prods: set[uuid.UUID] = set()
        rank_idx = 0
        for ver, blk, fts_rank in fts_rows:
            version_by_product[ver.product_id] = ver
            matched_blocks_map[ver.product_id].append(
                {
                    "block_id": str(blk.id),
                    "block_type": blk.block_type,
                    "title": blk.title,
                    "snippet": blk.content[:300],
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
            patterns = [f"%{raw_q}%"]
            for code_tok in _CODE_TOKEN_RE.findall(raw_q):
                pat = f"%{code_tok}%"
                if pat not in patterns:
                    patterns.append(pat)
            trgm_conditions = []
            for pat in patterns:
                trgm_conditions.append(ProductVersion.model_code.ilike(pat))
                trgm_conditions.append(ProductVersion.display_name.ilike(pat))
            trgm_stmt = _apply_scope(
                select(ProductVersion)
                .join(Product, Product.current_published_version_id == ProductVersion.id)
                .where(or_(*trgm_conditions))
                .limit(top_k * 2)
            )
            trgm_rows = list((await session.scalars(trgm_stmt)).all())
            for rank_idx, ver in enumerate(trgm_rows, start=1):
                version_by_product[ver.product_id] = ver
                rrf_scores[ver.product_id] += 1.2 / (RRF_K + rank_idx)

    # 3. Semantic search via pgvector cosine distance on active EmbeddingProfile
    if strategy in ("hybrid_default", "semantic_only") and embedding_provider is not None:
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
                    .limit(top_k * 3)
                )
                async with session.begin_nested():
                    vec_rows = (await session.execute(vec_stmt)).all()
            except Exception:
                logger.warning("Vector search failed; degrading gracefully to keyword results.", exc_info=True)
                vec_rows = []
            seen_vec_prods: set[uuid.UUID] = set()
            rank_idx = 0
            for ver, blk, dist in vec_rows:
                sim = max(0.0, 1.0 - float(dist or 0.0))
                if sim < MIN_VECTOR_SIMILARITY:
                    continue
                version_by_product[ver.product_id] = ver
                matched_blocks_map[ver.product_id].append(
                    {
                        "block_id": str(blk.id),
                        "block_type": blk.block_type,
                        "title": blk.title,
                        "snippet": blk.content[:300],
                        "source": "vector",
                        "score": round(sim, 4),
                    }
                )
                if ver.product_id not in seen_vec_prods:
                    seen_vec_prods.add(ver.product_id)
                    rank_idx += 1
                    rrf_scores[ver.product_id] += 1.0 / (RRF_K + rank_idx)

    ranked_ids = sorted(rrf_scores.keys(), key=lambda pid: rrf_scores[pid], reverse=True)[:top_k]

    internal_keys: set[str] = set()
    internal_labels: set[str] = set()
    if audience == "external":
        internal_keys, internal_labels = await get_internal_only_field_keys(session)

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
        hide_model = "model_code" in internal_keys
        blocks = matched_blocks_map[pid][:5]
        if audience == "external" and (internal_labels or hide_model):
            blocks = [
                {
                    **blk,
                    "snippet": _sanitize_snippet_for_external(
                        blk["snippet"],
                        internal_labels,
                        hidden_model_code=ver.model_code if hide_model else None,
                    ),
                }
                for blk in blocks
            ]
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
                "matched_fields": [],
                "matched_blocks": blocks,
                "matched_relations": [
                    {
                        "subject_id": r.subject_id,
                        "predicate": r.predicate,
                        "object_id": r.object_id,
                        "object_type": r.object_type,
                    }
                    for r in rels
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
    results: list[dict[str, Any]] = []

    for ver in versions:
        fvs = list(
            (
                await session.scalars(
                    select(ProductFieldValue).where(ProductFieldValue.product_version_id == ver.id)
                )
            ).all()
        )
        fv_map = {fv.field_key: fv for fv in fvs}

        matched: list[dict[str, Any]] = []
        unmatched: list[dict[str, Any]] = []
        unknown: list[dict[str, Any]] = []

        for cond in conditions:
            fkey = cond["field_key"]
            op = cond.get("op", "eq")
            target = cond.get("value")
            unit = cond.get("unit")

            if fkey in internal_keys:
                unknown.append({"field_key": fkey, "reason": "Field is restricted from external access."})
                continue

            fv = fv_map.get(fkey)
            if fv is None:
                unknown.append({"field_key": fkey, "reason": "Field not filled on this product."})
                continue

            vtype = FieldValueType(fv.value_type)
            if vtype == FieldValueType.NUMBER and fv.value_num is not None:
                try:
                    conv = convert_to_standard(float(target), unit, fv.standard_unit)
                    cmp_val = conv.standard_value
                except (UnitConversionError, TypeError, ValueError) as exc:
                    unknown.append({"field_key": fkey, "reason": str(exc)})
                    continue

                ok = (
                    (op == "eq" and fv.value_num == cmp_val)
                    or (op == "lte" and fv.value_num <= cmp_val)
                    or (op == "gte" and fv.value_num >= cmp_val)
                )
                entry = {"field_key": fkey, "actual": fv.value_num, "unit": fv.standard_unit, "target": cmp_val}
                (matched if ok else unmatched).append(entry)
            elif vtype in (FieldValueType.TEXT, FieldValueType.LONG_TEXT) and fv.value_text is not None:
                if op == "eq":
                    ok = fv.value_text.strip().lower() == str(target).strip().lower()
                else:
                    ok = str(target).lower() in fv.value_text.lower()
                entry = {"field_key": fkey, "actual": fv.value_text}
                (matched if ok else unmatched).append(entry)
            elif vtype in (FieldValueType.SINGLE_SELECT, FieldValueType.MULTI_SELECT):
                opts = set(fv.option_keys or [])
                ok = str(target) in opts
                entry = {"field_key": fkey, "actual": sorted(opts)}
                (matched if ok else unmatched).append(entry)
            elif vtype == FieldValueType.BOOLEAN and fv.value_bool is not None:
                expected_bool = target if isinstance(target, bool) else str(target).strip().lower() in ("true", "1", "yes")
                ok = fv.value_bool == expected_bool
                entry = {"field_key": fkey, "actual": fv.value_bool, "target": expected_bool}
                (matched if ok else unmatched).append(entry)
            elif vtype == FieldValueType.RANGE and (fv.value_num_min is not None or fv.value_num_max is not None):
                try:
                    conv = convert_to_standard(float(target), unit, fv.standard_unit)
                    cmp_val = conv.standard_value
                except (UnitConversionError, TypeError, ValueError) as exc:
                    unknown.append({"field_key": fkey, "reason": str(exc)})
                    continue
                min_ok = fv.value_num_min is None or (
                    cmp_val >= fv.value_num_min if fv.range_min_inclusive else cmp_val > fv.value_num_min
                )
                max_ok = fv.value_num_max is None or (
                    cmp_val <= fv.value_num_max if fv.range_max_inclusive else cmp_val < fv.value_num_max
                )
                ok = min_ok and max_ok
                entry = {
                    "field_key": fkey,
                    "actual": {"min": fv.value_num_min, "max": fv.value_num_max},
                    "unit": fv.standard_unit,
                    "target": cmp_val,
                }
                (matched if ok else unmatched).append(entry)
            elif vtype == FieldValueType.DATE and fv.value_date is not None:
                actual_iso = fv.value_date.date().isoformat()
                target_iso = str(target).strip()[:10]
                ok = (
                    (op == "eq" and actual_iso == target_iso)
                    or (op == "lte" and actual_iso <= target_iso)
                    or (op == "gte" and actual_iso >= target_iso)
                )
                entry = {"field_key": fkey, "actual": actual_iso, "target": target_iso}
                (matched if ok else unmatched).append(entry)
            else:
                unknown.append({"field_key": fkey, "reason": f"Unsupported match op '{op}' for type '{vtype.value}'."})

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
