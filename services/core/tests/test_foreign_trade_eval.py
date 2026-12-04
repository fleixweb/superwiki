from __future__ import annotations

import json
import os
import uuid
from datetime import datetime

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from superwiki_core.api import mcp_server
from superwiki_core.application.auth import ActorContext, issue_credential
from superwiki_core.application.fields import create_field_definition, update_field_definition
from superwiki_core.application.indexing import (
    ensure_active_embedding_profile,
    rebuild_product_version_index,
)
from superwiki_core.application.products import create_product_draft, publish_product_version
from superwiki_core.application.retrieval import unified_search
from superwiki_core.application.workflows import run_preset_workflow
from superwiki_core.config import settings
from superwiki_core.domain.enums import CredentialType, FieldGroup, FieldValueType
from superwiki_core.domain.fields import NormalizedFieldValue
from superwiki_core.infrastructure.db.models.product import KnowledgeBlock, ProductRelation
from superwiki_core.infrastructure.db.session import create_engine_from_url, get_db_session
from superwiki_core.infrastructure.providers import selector
from superwiki_core.main import app
from superwiki_core.seed.loader import seed_default_fields

PG = pytest.mark.skipif(
    os.environ.get("RUN_PG_INTEGRATION") != "1", reason="Requires PG16 + pgvector"
)
ADMIN = ActorContext(actor_type="admin")


@pytest.mark.parametrize("kind", ["long_text", "parameter_table"])
def test_chunking_retains_context_and_late_rows_without_database(kind):
    from superwiki_core.application.indexing import chunk_field_content

    header = "液压件 | EX200-1 | 性能参数 / specs_performance"
    rows = [f"项目{i:03d}: 已确认规格与测试条件" * 3 for i in range(60)]
    value = (
        "\n".join(rows)
        if kind == "long_text"
        else {
            "columns": ["项目", "规格", "测试条件"],
            "rows": rows,
        }
    )
    chunks = chunk_field_content(value, header=header, value_type=kind)
    assert len(chunks) > 3
    assert all(chunk.startswith(header + "\n") and len(chunk) <= 600 for chunk in chunks)
    assert all(row in "\n".join(chunks) for row in rows)
    if kind == "parameter_table":
        assert all("测试条件" in chunk.splitlines()[1] for chunk in chunks)


@pytest.mark.parametrize(
    ("value", "condition", "expected"),
    [
        (
            NormalizedFieldValue(FieldValueType.NUMBER, value_num=200, standard_unit="bar"),
            {"op": "gte", "value": 20, "unit": "MPa"},
            "matched",
        ),
        (
            NormalizedFieldValue(FieldValueType.NUMBER, value_num=100, standard_unit="bar"),
            {"op": "gte", "value": 20, "unit": "MPa"},
            "unmatched",
        ),
        (
            NormalizedFieldValue(FieldValueType.TEXT, value_text="Diesel engine"),
            {"op": "contains", "value": "DIESEL"},
            "matched",
        ),
        (
            NormalizedFieldValue(FieldValueType.SINGLE_SELECT, option_keys=["quiet"]),
            {"op": "eq", "value": "quiet"},
            "matched",
        ),
        (
            NormalizedFieldValue(FieldValueType.MULTI_SELECT, option_keys=["50hz", "60hz"]),
            {"op": "eq", "value": "60hz"},
            "matched",
        ),
        (
            NormalizedFieldValue(FieldValueType.MULTI_SELECT, option_keys=["50hz", "60hz"]),
            {"op": "includes", "value": "60hz"},
            "matched",
        ),
        (
            NormalizedFieldValue(FieldValueType.MULTI_SELECT, option_keys=[]),
            {"op": "eq", "value": "60hz"},
            "unknown",
        ),
        (
            NormalizedFieldValue(FieldValueType.SINGLE_SELECT, option_keys=["quiet"]),
            {"op": "eq", "value": None},
            "unknown",
        ),
        (
            NormalizedFieldValue(FieldValueType.SINGLE_SELECT, option_keys=["quiet"]),
            {"op": "eq", "value": {}},
            "unknown",
        ),
        (
            NormalizedFieldValue(FieldValueType.MULTI_SELECT, option_keys=["quiet"]),
            {"op": "all", "value": [None]},
            "unknown",
        ),
        (
            NormalizedFieldValue(FieldValueType.BOOLEAN, value_bool=False),
            {"op": "eq", "value": False},
            "matched",
        ),
        (
            NormalizedFieldValue(FieldValueType.BOOLEAN, value_bool=False),
            {"op": "eq", "value": "unknown"},
            "unknown",
        ),
        (
            NormalizedFieldValue(
                FieldValueType.RANGE, value_num_min=10, value_num_max=20, standard_unit="bar"
            ),
            {"op": "eq", "value": 1.5, "unit": "MPa"},
            "matched",
        ),
        (
            NormalizedFieldValue(FieldValueType.RANGE, value_num_min=10, standard_unit="bar"),
            {"op": "eq", "value": 15, "unit": "bar"},
            "unknown",
        ),
        (
            NormalizedFieldValue(FieldValueType.RANGE, value_num_min=10, standard_unit="bar"),
            {"op": "eq", "value": 5, "unit": "bar"},
            "unmatched",
        ),
        (
            NormalizedFieldValue(FieldValueType.RANGE, value_num_min=10, standard_unit="bar"),
            {"op": "gte", "value": 20, "unit": "bar"},
            "unknown",
        ),
        (
            NormalizedFieldValue(FieldValueType.RANGE, value_num_max=20, standard_unit="bar"),
            {"op": "lte", "value": 10, "unit": "bar"},
            "unknown",
        ),
        (
            NormalizedFieldValue(
                FieldValueType.RANGE, value_num_min=10, value_num_max=30, standard_unit="bar"
            ),
            {"op": "gte", "value": 20, "unit": "bar"},
            "unknown",
        ),
        (
            NormalizedFieldValue(FieldValueType.RANGE, value_num_max=10, standard_unit="bar"),
            {"op": "gte", "value": 20, "unit": "bar"},
            "unmatched",
        ),
        (
            NormalizedFieldValue(FieldValueType.NUMBER, value_num=100),
            {"op": "gte", "value": 200, "unit": "MPa"},
            "unknown",
        ),
        (
            NormalizedFieldValue(FieldValueType.DATE, value_date=datetime(2026, 12, 5)),
            {"op": "gte", "value": "2026-01-01"},
            "matched",
        ),
        (
            NormalizedFieldValue(FieldValueType.TEXT, value_text=""),
            {"op": "contains", "value": "diesel"},
            "unknown",
        ),
        (None, {"op": "eq", "value": False}, "unknown"),
        (
            NormalizedFieldValue(FieldValueType.NUMBER, value_num=10),
            {"op": "invalid", "value": 20},
            "unknown",
        ),
    ],
)
def test_open_world_typed_conditions_without_database(value, condition, expected):
    from superwiki_core.domain.requirements import evaluate_conditions

    result = evaluate_conditions(
        {"spec": value} if value is not None else {}, [{"field_key": "spec", **condition}]
    )
    assert len(result[expected]) == 1
    assert sum(len(entries) for entries in result.values()) == 1


def test_restricted_condition_never_reads_or_returns_actual_value_without_database():
    from superwiki_core.domain.requirements import evaluate_conditions

    result = evaluate_conditions(
        {"cost": NormalizedFieldValue(FieldValueType.TEXT, value_text="PRIVATE_PRICE")},
        [{"field_key": "cost", "op": "eq", "value": "PRIVATE_PRICE"}],
        restricted_keys={"cost"},
    )
    assert len(result["unknown"]) == 1
    assert "PRIVATE_PRICE" not in json.dumps(result)


def test_long_paragraphs_and_dictionary_tables_preserve_all_content_without_database():
    from superwiki_core.application.indexing import chunk_field_content

    value = "A" * 1900
    chunks = chunk_field_content(
        value, header="Product | MODEL-1 | Details", value_type="long_text"
    )
    assert "".join(chunk.split("\n", 1)[1] for chunk in chunks) == value
    table = {f"dimension_{i}": f"{i} mm" for i in range(150)}
    chunks = chunk_field_content(
        table, header="Product | MODEL-1 | Parameters", value_type="parameter_table"
    )
    assert len(chunks) > 3
    assert all(len(chunk) <= 600 for chunk in chunks)
    assert "dimension_149: 149 mm" in "\n".join(chunks)


def test_oversized_context_does_not_create_one_character_embedding_blocks():
    from superwiki_core.application.indexing import chunk_field_content

    chunks = chunk_field_content(
        {"columns": [f"parameter_column_{i:03d}" for i in range(80)], "rows": ["X" * 3000]},
        header="Product" * 100 + " | MODEL-1 | " + "Field" * 100,
        value_type="parameter_table",
    )
    assert len(chunks) < 40
    assert all(len(chunk) <= 600 and "MODEL-1" in chunk for chunk in chunks)
    assert "parameter_column_079" in "\n".join(chunks)


def test_bounded_header_keeps_full_model_so_later_privacy_sanitization_is_safe():
    from superwiki_core.application.indexing import chunk_field_content
    from superwiki_core.application.retrieval import _sanitize_snippet_for_external

    model = "CONFIDENTIAL-" + "A" * 110
    chunks = chunk_field_content(
        "public text", header="P" * 210 + f" | {model} | notes / attributes", value_type="long_text"
    )
    assert model in chunks[0]
    sanitized = _sanitize_snippet_for_external(chunks[0], {"model_code"}, hidden_model_code=model)
    assert "CONFIDENTIAL" not in sanitized


def test_privacy_sanitization_precedes_late_snippet_header_truncation():
    from superwiki_core.application.retrieval import _block_preview

    model = "SECRET-MODEL-1"
    block = KnowledgeBlock(
        content="P" * 95 + f" | {model} | Notes\n" + "x" * 350 + "\nLATE-MATCH",
        title="P" * 95 + f" | {model} | Notes",
    )
    preview = _block_preview(
        block, query="LATE-MATCH", internal_labels={"model_code"}, hidden_model_code=model
    )
    assert "SECRET" not in json.dumps(preview)
    assert "| SE" not in preview["snippet"]
    assert "LATE-MATCH" in preview["snippet"]


@pytest_asyncio.fixture
async def catalog(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    monkeypatch.setattr(settings, "embedding_mode", "none")
    monkeypatch.setattr(selector, "_overrides_loaded", True)
    selector.reset_embedding_selection_cache()
    engine = create_engine_from_url(os.environ["SUPERWIKI_DATABASE_URL"])
    connection = await engine.connect()
    transaction = await connection.begin()
    factory = async_sessionmaker(
        connection,
        expire_on_commit=False,
        autoflush=False,
        join_transaction_mode="create_savepoint",
    )

    async def override_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db
    keys = {
        name: "eval_" + name + "_" + uuid.uuid4().hex[:8]
        for name in ("pressure", "notes", "table", "cost", "noai", "missing", "boolean")
    }
    products = []
    catalog_code = "EVAL-" + uuid.uuid4().hex
    try:
        async with factory() as session:
            await seed_default_fields(session)
            for name, kind, label, caps in [
                ("pressure", FieldValueType.NUMBER, "额定压力", {}),
                ("notes", FieldValueType.LONG_TEXT, "维护说明", {}),
                ("table", FieldValueType.PARAMETER_TABLE, "性能参数", {}),
                ("cost", FieldValueType.TEXT, "内部价格", {"visibility": "internal_only"}),
                ("noai", FieldValueType.LONG_TEXT, "人工备注", {"ai_enabled": False}),
                ("missing", FieldValueType.TEXT, "认证证书", {}),
                ("boolean", FieldValueType.BOOLEAN, "防护配置", {}),
            ]:
                await create_field_definition(
                    session,
                    actor=ADMIN,
                    field_key=keys[name],
                    value_type=kind,
                    group_key=FieldGroup.SPECS_PERFORMANCE,
                    label_i18n={"zh": label},
                    standard_unit="bar" if name == "pressure" else None,
                    capabilities=caps,
                )
            for index, pressure in zip((1, 2, 3, 5), (100, None, 220, 250), strict=True):
                fields = [
                    {
                        "field_key": keys["notes"],
                        "value": "\n".join(
                            f"维护项目{i:03d}: 确认密封组件和润滑要求。" * 4 for i in range(45)
                        ),
                    },
                    {
                        "field_key": keys["table"],
                        "value": {
                            "columns": ["项目", "额定值", "条件"],
                            "rows": [
                                {"项目": f"工况{i:03d}", "额定值": i, "条件": "连续运行"}
                                for i in range(60)
                            ],
                        },
                    },
                    {"field_key": keys["cost"], "value": "PRIVATE_PRICE"},
                    {"field_key": keys["noai"], "value": "NO_AI_NOTE\n" * 80},
                    {"field_key": keys["boolean"], "value": index == 3},
                    {"field_key": "images", "value": {"asset_id": str(uuid.uuid4())}},
                ]
                if pressure is not None:
                    fields.append({"field_key": keys["pressure"], "value": pressure, "unit": "bar"})
                product, version = await create_product_draft(
                    session,
                    actor=ADMIN,
                    display_name=f"液压泵总成 {catalog_code}",
                    model_code=f"EX200-{index}",
                    fields=fields,
                )
                await publish_product_version(
                    session, actor=ADMIN, product_id=product.id, version_id=version.id
                )
                for status in ("confirmed", "candidate", "rejected"):
                    session.add(
                        ProductRelation(
                            product_version_id=version.id,
                            subject_id=version.model_code,
                            predicate="compatible_with",
                            object_id=f"SEAL-{status}",
                            status=status,
                        )
                    )
                products.append((product, version))
            await session.commit()
        yield factory, keys, products
    finally:
        app.dependency_overrides.pop(get_db_session, None)
        selector.reset_embedding_selection_cache()
        await transaction.rollback()
        await connection.close()
        await engine.dispose()


@PG
@pytest.mark.asyncio
async def test_exact_model_recall_and_similar_model_confusion(catalog):
    factory, _, products = catalog
    async with factory() as session:
        for product, version in products:
            result = await unified_search(
                session, query=version.model_code, allowed_product_ids={p.id for p, _ in products}
            )
            assert result["items"][0]["product_id"] == str(product.id)
        result = await unified_search(
            session, query="EX200-9", allowed_product_ids={p.id for p, _ in products}
        )
        assert result["items"] == []
        for literal in ("EX200_1", "%"):
            result = await unified_search(
                session, query=literal, allowed_product_ids={p.id for p, _ in products}
            )
            assert result["items"] == []


@PG
@pytest.mark.asyncio
async def test_fine_chunks_recall_late_table_rows_and_protect_embedding(catalog):
    factory, keys, products = catalog

    class RecordingEmbedding:
        dimensions = 32

        def __init__(self):
            self.texts = []

        async def embed_texts(self, texts):
            self.texts.extend(texts)
            return [[0.1] * 32 for _ in texts]

    provider = RecordingEmbedding()
    product, version = products[0]
    async with factory() as session:
        profile = await ensure_active_embedding_profile(
            session,
            profile_key="eval:" + uuid.uuid4().hex,
            provider="fixture",
            model_name="recording",
            dimensions=32,
        )
        blocks = await rebuild_product_version_index(
            session,
            product_version_id=version.id,
            embedding_provider=provider,
            embedding_profile=profile,
        )
        table_blocks = [b for b in blocks if keys["table"] in b.structured_jsonb]
        assert len(table_blocks) > 3
        assert all(b.content.startswith(f"{version.display_name} | EX200-1") for b in table_blocks)
        assert all("性能参数" in b.content and "额定值" in b.content for b in table_blocks)
        assert "PRIVATE_PRICE" not in "\n".join(provider.texts)
        assert "NO_AI_NOTE" not in "\n".join(provider.texts)
        assert all(
            keys["noai"] not in b.structured_jsonb
            or (b.block_type == "internal_only" and b.ai_enabled is False)
            for b in blocks
        )
        assert all("images" not in b.structured_jsonb for b in blocks)
        result = await unified_search(session, query="工况059", allowed_product_ids={product.id})
        assert result["items"][0]["product_id"] == str(product.id)
        assert any("工况059" in b["snippet"] for b in result["items"][0]["matched_blocks"])
        semantic = await unified_search(
            session,
            query="operating conditions",
            strategy="semantic_only",
            embedding_provider=provider,
            embedding_profile_key=profile.profile_key,
            allowed_product_ids={product.id},
        )
        assert semantic["items"][0]["product_id"] == str(product.id)


@PG
@pytest.mark.asyncio
async def test_filters_preserve_unknown_rank_known_first_and_return_confirmed_relations(catalog):
    factory, keys, products = catalog
    async with factory() as session:
        result = await unified_search(
            session,
            query="",
            filters=[{"field_key": keys["pressure"], "op": "gte", "value": 20, "unit": "MPa"}],
            allowed_product_ids={p.id for p, _ in products},
        )
        ids = [item["product_id"] for item in result["items"]]
        assert set(ids[:2]) == {str(products[2][0].id), str(products[3][0].id)}
        assert ids[2:] == [str(products[1][0].id)]
        assert (
            result["items"][2]["filter_evaluation"]["unknown"][0]["field_key"] == keys["pressure"]
        )
        assert all(
            [r["object_id"] for r in item["matched_relations"]] == ["SEAL-confirmed"]
            for item in result["items"]
        )
        combined = await unified_search(
            session,
            query="液压泵",
            filters=[{"field_key": keys["pressure"], "op": "gte", "value": 20, "unit": "MPa"}],
            top_k=1,
            allowed_product_ids={p.id for p, _ in products},
        )
        assert combined["items"][0]["filter_evaluation"]["unknown"] == []
        assert combined["items"][0]["matched_fields"][0]["field_key"] == keys["pressure"]


@PG
@pytest.mark.asyncio
async def test_evidence_fields_workflow_citations_and_explicit_gaps(catalog):
    factory, keys, products = catalog
    product, version = products[2]
    async with factory() as session:
        result = await run_preset_workflow(
            session,
            actor=ADMIN,
            workflow_key="customer_reply_draft",
            query="EX200-3 额定压力 认证证书",
            allowed_product_ids={product.id},
        )
        citation = result["citations"][0]
        assert citation["version_number"] == version.version_number
        assert 0 < len(citation["matched_fields"]) <= 8
        pressure = next(f for f in citation["matched_fields"] if f["field_key"] == keys["pressure"])
        assert pressure == {
            "field_key": keys["pressure"],
            "label": "额定压力",
            "value": 220.0,
            "unit": "bar",
            "version_number": version.version_number,
        }
        assert any(
            g["field_key"] == keys["missing"] and g["product_id"] == str(product.id)
            for g in result["evidence_gaps"]
        )
        assert "PRIVATE_PRICE" not in json.dumps(result)
        assert "NO_AI_NOTE" not in json.dumps(result)


@PG
@pytest.mark.asyncio
async def test_external_restricted_filters_are_unknown_without_value_leak(catalog):
    factory, keys, products = catalog
    async with factory() as session:
        result = await unified_search(
            session,
            query="",
            filters=[{"field_key": keys["cost"], "op": "eq", "value": "x"}],
            allowed_product_ids={p.id for p, _ in products},
        )
        assert len(result["items"]) == 4
        assert all(item["filter_evaluation"]["matched"] == [] for item in result["items"])
        assert all(len(item["filter_evaluation"]["unknown"]) == 1 for item in result["items"])
        assert "PRIVATE_PRICE" not in json.dumps(result)
        for field in ("cost", "noai"):
            hidden = await unified_search(
                session,
                query="PRIVATE_PRICE" if field == "cost" else "NO_AI_NOTE",
                allowed_product_ids={p.id for p, _ in products},
            )
            assert hidden["items"] == []


@PG
@pytest.mark.asyncio
@pytest.mark.parametrize("entrypoint", ["agent", "admin", "mcp"])
async def test_search_contract_passes_filters_and_keeps_actor_scope(
    catalog, monkeypatch, entrypoint
):
    factory, keys, products = catalog
    filters = [{"field_key": keys["pressure"], "op": "gte", "value": 20, "unit": "MPa"}]
    expected_ids = {str(products[1][0].id), str(products[2][0].id), str(products[3][0].id)}
    if entrypoint == "mcp":
        monkeypatch.setattr(mcp_server, "async_session_factory", factory)
        result = await mcp_server.search_products(products[0][1].display_name, filters=filters)
        actual_ids = {i["product_id"] for i in result["items"]} & {str(p.id) for p, _ in products}
        assert actual_ids == expected_ids
    else:
        async with factory() as session:
            _, key = await issue_credential(
                session,
                credential_type=CredentialType.AGENT_API_KEY
                if entrypoint == "agent"
                else CredentialType.ADMIN_ACCOUNT,
                name="eval-reader",
                allowed_scopes={
                    "actions": ["read_products"],
                    "product_ids": [str(products[2][0].id)],
                },
            )
            await session.commit()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                f"/api/v1/{entrypoint}/search",
                headers={"Authorization": f"Bearer {key}"},
                json={"query": products[0][1].display_name, "filters": filters},
            )
        assert response.status_code == 200, response.text
        actual_ids = {i["product_id"] for i in response.json()["items"]}
        if entrypoint == "agent":
            assert actual_ids == {str(products[2][0].id)}
        else:
            assert expected_ids <= actual_ids


@PG
@pytest.mark.asyncio
async def test_one_hop_relation_recall_uses_confirmed_edges_only(catalog):
    factory, _, products = catalog
    async with factory() as session:
        for status in ("confirmed", "candidate", "rejected"):
            result = await unified_search(
                session, query=f"SEAL-{status}", allowed_product_ids={products[0][0].id}
            )
            assert bool(result["items"]) is (status == "confirmed")
            if result["items"]:
                assert result["items"][0]["matched_relations"][0]["object_id"] == "SEAL-confirmed"


@PG
@pytest.mark.asyncio
async def test_internal_model_and_reclassified_fields_cannot_leak_from_stale_index(catalog):
    factory, keys, products = catalog
    product, version = products[0]
    async with factory() as session:
        await update_field_definition(
            session,
            actor=ADMIN,
            field_key="model_code",
            capabilities={"visibility": "internal_only"},
        )
        await update_field_definition(
            session,
            actor=ADMIN,
            field_key=keys["pressure"],
            capabilities={"visibility": "internal_only"},
        )
        external = await unified_search(
            session, query=version.model_code, allowed_product_ids={product.id}
        )
        assert external["items"] == []
        external = await unified_search(session, query="额定压力", allowed_product_ids={product.id})
        assert external["items"] == []
        blocks = await rebuild_product_version_index(session, product_version_id=version.id)
        assert all(version.model_code not in block.content for block in blocks if block.ai_enabled)
        external = await unified_search(
            session, query=version.display_name, allowed_product_ids={product.id}
        )
        assert external["items"][0]["model_code"] is None
        assert version.model_code not in json.dumps(external)
        internal = await unified_search(
            session, query=version.model_code, audience="internal", allowed_product_ids={product.id}
        )
        assert internal["items"][0]["model_code"] == version.model_code


@PG
@pytest.mark.asyncio
async def test_ai_disabled_model_is_never_embedded_even_without_a_dynamic_model_value(catalog):
    factory, _, products = catalog
    async with factory() as session:
        await update_field_definition(
            session, actor=ADMIN, field_key="model_code", capabilities={"ai_enabled": False}
        )
        blocks = await rebuild_product_version_index(session, product_version_id=products[0][1].id)
        assert all(
            products[0][1].model_code not in block.content for block in blocks if block.ai_enabled
        )


@PG
@pytest.mark.asyncio
async def test_malformed_filter_metadata_is_rejected_without_server_error(catalog):
    from superwiki_core.application.errors import DomainServiceError

    factory, keys, products = catalog
    async with factory() as session:
        for condition in (
            {"field_key": ["bad"], "op": "eq", "value": 1},
            {"field_key": keys["pressure"], "op": "gte", "value": 1, "unit": ["bar"]},
        ):
            with pytest.raises(DomainServiceError) as caught:
                await unified_search(
                    session, query="", filters=[condition], allowed_product_ids={products[0][0].id}
                )
            assert caught.value.status_code == 422


@PG
@pytest.mark.asyncio
async def test_empty_query_without_filters_does_not_browse_every_product(catalog):
    factory, _, products = catalog
    async with factory() as session:
        result = await unified_search(
            session, query="", allowed_product_ids={p.id for p, _ in products}
        )
        assert result["items"] == []
        assert await session.scalar(select(KnowledgeBlock.id).limit(1)) is not None
