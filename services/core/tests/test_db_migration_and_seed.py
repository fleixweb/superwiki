from __future__ import annotations

import os

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from superwiki_core.application.auth import issue_credential
from superwiki_core.domain.enums import CredentialType
from superwiki_core.infrastructure.db.models.governance import AuditLog
from superwiki_core.infrastructure.db.session import create_engine_from_url, get_db_session
from superwiki_core.main import app
from superwiki_core.seed.loader import seed_default_fields

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_PG_INTEGRATION") != "1",
    reason="PostgreSQL integration tests require RUN_PG_INTEGRATION=1 and a live PostgreSQL instance.",
)


@pytest.mark.asyncio
async def test_pg_schema_and_idempotent_seed() -> None:
    engine = create_engine_from_url(os.environ["SUPERWIKI_DATABASE_URL"])
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            exts = set(
                (
                    await session.scalars(
                        text("SELECT extname FROM pg_extension WHERE extname IN ('vector', 'pg_trgm');")
                    )
                ).all()
            )
            assert exts == {"vector", "pg_trgm"}

            first_inserted = await seed_default_fields(session)
            await session.commit()
            assert first_inserted == 53

            second_inserted = await seed_default_fields(session)
            await session.commit()
            assert second_inserted == 0
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_stage1_end_to_end_consistency() -> None:
    """Verifies all Stage 1 exit criteria against a live PostgreSQL 16 + pgvector DB."""
    engine = create_engine_from_url(os.environ["SUPERWIKI_DATABASE_URL"])
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_db():
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db_session] = override_db
    try:
        async with session_factory() as setup_session:
            await seed_default_fields(setup_session)
            _, admin_key = await issue_credential(
                setup_session,
                credential_type=CredentialType.ADMIN_ACCOUNT,
                name="ci-admin",
            )
            _, agent_key = await issue_credential(
                setup_session,
                credential_type=CredentialType.AGENT_API_KEY,
                name="ci-agent",
                allowed_scopes={"actions": ["read_products", "propose_changes"]},
            )
            _, widget_key = await issue_credential(
                setup_session,
                credential_type=CredentialType.WIDGET_KEY,
                name="ci-widget",
            )
            await setup_session.commit()

        admin_headers = {"Authorization": f"Bearer {admin_key}"}
        agent_headers = {"Authorization": f"Bearer {agent_key}"}
        widget_headers = {"Authorization": f"Bearer {widget_key}"}

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Admin creates a custom foreign-trade field
            r_field = await client.post(
                "/api/v1/admin/fields",
                headers=admin_headers,
                json={
                    "field_key": "impeller_diameter",
                    "group_key": "specs_performance",
                    "value_type": "number",
                    "label_i18n": {"zh": "叶轮直径", "en": "Impeller Diameter"},
                    "standard_unit": "mm",
                },
            )
            assert r_field.status_code == 201, r_field.text
            assert r_field.json()["capabilities"]["is_builtin"] is False

            # 2. Admin creates a draft product with unit conversion (1500g -> 1.5kg)
            r_prod = await client.post(
                "/api/v1/admin/products",
                headers=admin_headers,
                json={
                    "display_name": "304 Stainless Industrial Pump",
                    "model_code": "SW-3000X",
                    "fields": [
                        {"field_key": "weight", "value": 1500, "unit": "g"},
                        {"field_key": "impeller_diameter", "value": 12, "unit": "cm"},
                    ],
                },
            )
            assert r_prod.status_code == 201, r_prod.text
            product_id = r_prod.json()["product_id"]
            v1_id = r_prod.json()["version_id"]

            # 3. Draft isolation: Agent cannot read unpublished draft
            r_draft_read = await client.get(f"/api/v1/agent/products/{product_id}", headers=agent_headers)
            assert r_draft_read.status_code == 404
            assert r_draft_read.json()["code"] == "NOT_PUBLISHED"

            # 4. Credential isolation: Agent cannot publish directly
            r_agent_pub = await client.post(
                f"/api/v1/admin/products/{product_id}/versions/{v1_id}/publish",
                headers=agent_headers,
            )
            assert r_agent_pub.status_code == 403

            # 5. Admin publishes v1 -> freezes schema snapshot
            r_pub = await client.post(
                f"/api/v1/admin/products/{product_id}/versions/{v1_id}/publish",
                headers=admin_headers,
            )
            assert r_pub.status_code == 200, r_pub.text
            assert r_pub.json()["status"] == "published"
            assert "impeller_diameter" in r_pub.json()["schema_snapshot"]["fields"]

            # 6. Published version is immutable
            r_edit_pub = await client.patch(
                f"/api/v1/admin/products/{product_id}/versions/{v1_id}",
                headers=admin_headers,
                json={"fields": [{"field_key": "weight", "value": 2, "unit": "kg"}]},
            )
            assert r_edit_pub.status_code == 409
            assert r_edit_pub.json()["code"] == "VERSION_IMMUTABLE"

            # 7. Incompatible field type change forks definition v2 without breaking v1 snapshot
            r_fork = await client.patch(
                "/api/v1/admin/fields/impeller_diameter",
                headers=admin_headers,
                json={"value_type": "text"},
            )
            assert r_fork.status_code == 200
            assert r_fork.json()["forked_new_version"] is True
            assert r_fork.json()["definition_version"] == 2

            # Agent reads published v1: still sees v1 number value (120.0mm) & v1 snapshot
            r_v1 = await client.get(f"/api/v1/agent/products/{product_id}", headers=agent_headers)
            assert r_v1.status_code == 200
            assert r_v1.json()["fields"]["weight"] == pytest.approx(1.5)
            assert r_v1.json()["fields"]["impeller_diameter"] == pytest.approx(120.0)
            assert r_v1.json()["schema_snapshot"]["fields"]["impeller_diameter"]["value_type"] == "number"

            # 8. Widget credential rejected on Agent proposal endpoint
            r_widget_prop = await client.post(
                "/api/v1/agent/proposals",
                headers=widget_headers,
                json={
                    "product_id": product_id,
                    "base_version_id": v1_id,
                    "summary": "Illegal widget write",
                    "proposed_changes": [{"field_key": "brand", "action": "set", "value": "Evil"}],
                },
            )
            assert r_widget_prop.status_code == 403

            # 9. Agent submits two competing proposals P1 & P2 against v1
            r_p1 = await client.post(
                "/api/v1/agent/proposals",
                headers=agent_headers,
                json={
                    "product_id": product_id,
                    "base_version_id": v1_id,
                    "summary": "Update weight to 2kg and add brand",
                    "proposed_changes": [
                        {"field_key": "weight", "action": "set", "value": 2, "unit": "kg"},
                        {"field_key": "brand", "action": "set", "value": "SuperPump"},
                    ],
                },
            )
            assert r_p1.status_code == 201, r_p1.text
            p1_id = r_p1.json()["proposal_id"]

            r_p2 = await client.post(
                "/api/v1/agent/proposals",
                headers=agent_headers,
                json={
                    "product_id": product_id,
                    "base_version_id": v1_id,
                    "summary": "Competing update on weight",
                    "proposed_changes": [{"field_key": "weight", "action": "set", "value": 3, "unit": "kg"}],
                },
            )
            assert r_p2.status_code == 201
            p2_id = r_p2.json()["proposal_id"]

            # Agent cannot confirm its own proposal
            r_self_confirm = await client.post(
                f"/api/v1/admin/proposals/{p1_id}/confirm",
                headers=agent_headers,
            )
            assert r_self_confirm.status_code == 403

            # Admin confirms P1 -> publishes v2
            r_confirm1 = await client.post(
                f"/api/v1/admin/proposals/{p1_id}/confirm",
                headers=admin_headers,
            )
            assert r_confirm1.status_code == 200, r_confirm1.text
            assert r_confirm1.json()["version_number"] == 2

            # Admin attempts to confirm stale P2 -> optimistic lock conflict 409
            r_confirm2 = await client.post(
                f"/api/v1/admin/proposals/{p2_id}/confirm",
                headers=admin_headers,
            )
            assert r_confirm2.status_code == 409
            assert r_confirm2.json()["code"] == "VERSION_CONFLICT"

            # Verify v2 active & historical v1 still readable
            r_v2 = await client.get(f"/api/v1/agent/products/{product_id}", headers=agent_headers)
            assert r_v2.status_code == 200
            assert r_v2.json()["version_number"] == 2
            assert r_v2.json()["fields"]["brand"] == "SuperPump"
            assert r_v2.json()["fields"]["weight"] == pytest.approx(2.0)

            r_hist_v1 = await client.get(
                f"/api/v1/agent/products/{product_id}",
                params={"version_id": v1_id},
                headers=agent_headers,
            )
            assert r_hist_v1.status_code == 200
            assert r_hist_v1.json()["version_number"] == 1
            assert r_hist_v1.json()["fields"]["weight"] == pytest.approx(1.5)

        # 10. Verify audit trail recorded key operations
        async with session_factory() as audit_session:
            actions = set((await audit_session.scalars(select(AuditLog.action))).all())
            assert {
                "create_field_definition",
                "fork_field_definition_version",
                "create_product_draft",
                "publish_product_version",
                "create_change_proposal",
                "confirm_change_proposal",
            }.issubset(actions)
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_stage2_import_review_and_retention_e2e(tmp_path) -> None:
    """Verifies Stage 2 exit criteria: Codex/dsh push idempotency, PG task queue,
    source locators, review-to-publish, and deleting source without deleting published product.
    """
    from superwiki_core.application.importing import process_next_import_task
    from superwiki_core.config import settings
    from superwiki_core.infrastructure.storage import LocalFileStorage

    orig_storage = settings.storage_root
    settings.storage_root = str(tmp_path)
    engine = create_engine_from_url(os.environ["SUPERWIKI_DATABASE_URL"])
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_db():
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db_session] = override_db
    try:
        async with session_factory() as setup_session:
            await seed_default_fields(setup_session)
            _, admin_key = await issue_credential(
                setup_session,
                credential_type=CredentialType.ADMIN_ACCOUNT,
                name="stage2-admin",
            )
            _, agent_key = await issue_credential(
                setup_session,
                credential_type=CredentialType.AGENT_API_KEY,
                name="stage2-codex-agent",
                allowed_scopes={"actions": ["read_products", "push_import_candidates"]},
            )
            await setup_session.commit()

        admin_headers = {"Authorization": f"Bearer {admin_key}"}
        agent_headers = {"Authorization": f"Bearer {agent_key}"}
        storage = LocalFileStorage(tmp_path)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # Path A: Codex/dsh pushes structured candidates with Idempotency-Key
            push_payload = {
                "source_type": "codex_skill",
                "source_label": "valve_photo_01.jpg",
                "products": [
                    {
                        "display_name": "Brass Ball Valve DN25",
                        "model_code": "BV-DN25",
                        "fields": [{"field_key": "material", "value": "Brass"}],
                    }
                ],
            }
            r_push1 = await client.post(
                "/api/v1/agent/import-candidates",
                headers={**agent_headers, "Idempotency-Key": "codex-batch-001"},
                json=push_payload,
            )
            assert r_push1.status_code == 201, r_push1.text
            assert r_push1.json()["created_new"] is True
            assert r_push1.json()["status"] == "review_required"

            # Retry with same Idempotency-Key -> idempotent replay
            r_push2 = await client.post(
                "/api/v1/agent/import-candidates",
                headers={**agent_headers, "Idempotency-Key": "codex-batch-001"},
                json=push_payload,
            )
            assert r_push2.status_code == 201
            assert r_push2.json()["created_new"] is False
            assert r_push2.json()["import_job_id"] == r_push1.json()["import_job_id"]

            # Path B: Admin uploads CSV -> queued in PG -> Worker claims & parses -> Review -> Publish -> Delete source
            csv_bytes = "产品名,型号,材质\n电动执行器,ACT-900,压铸铝\n".encode()
            r_up = await client.post(
                "/api/v1/admin/imports",
                params={"source_type": "csv"},
                headers={**admin_headers, "Idempotency-Key": "csv-import-001"},
                files={"file": ("actuators.csv", csv_bytes, "text/csv")},
            )
            assert r_up.status_code == 202, r_up.text
            job_id = r_up.json()["import_job_id"]
            task_id = r_up.json()["task_id"]

            # Cannot delete source while processing
            r_del_early = await client.delete(f"/api/v1/admin/imports/{job_id}/source", headers=admin_headers)
            assert r_del_early.status_code == 409
            assert r_del_early.json()["code"] == "SOURCE_IN_USE"

            # Worker claims and executes task
            async with session_factory() as worker_session:
                claimed = await process_next_import_task(
                    worker_session,
                    worker_id="ci-worker-1",
                    storage=storage,
                )
                await worker_session.commit()
                assert claimed is not None
                assert str(claimed.id) == task_id

            # Verify task succeeded
            r_task = await client.get(f"/api/v1/admin/tasks/{task_id}", headers=admin_headers)
            assert r_task.status_code == 200
            assert r_task.json()["status"] == "succeeded"

            # Inspect parsed candidates & source locator
            r_cands = await client.get(f"/api/v1/admin/imports/{job_id}/candidates", headers=admin_headers)
            assert r_cands.status_code == 200
            cands = r_cands.json()
            assert len(cands) == 1
            cand_id = cands[0]["candidate_id"]
            assert cands[0]["source_locator"]["row"] == 2

            # Admin reviews & publishes candidate
            r_rev = await client.post(
                f"/api/v1/admin/imports/{job_id}/review",
                headers=admin_headers,
                json={
                    "candidate_id": cand_id,
                    "decision": "approve",
                    "publish_immediately": True,
                },
            )
            assert r_rev.status_code == 200, r_rev.text
            published_product_id = r_rev.json()["target_product_id"]
            assert published_product_id is not None

            # Delete raw CSV source file after publish
            r_del = await client.delete(f"/api/v1/admin/imports/{job_id}/source", headers=admin_headers)
            assert r_del.status_code == 200
            assert r_del.json()["status"] == "deleted"

            # Published product remains intact and readable by Agent
            r_read = await client.get(f"/api/v1/agent/products/{published_product_id}", headers=agent_headers)
            assert r_read.status_code == 200
            assert r_read.json()["display_name"] == "电动执行器"
            assert r_read.json()["fields"]["material"] == "压铸铝"
    finally:
        settings.storage_root = orig_storage
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_stage3_hybrid_search_compare_match_and_rag_e2e() -> None:
    """Verifies Stage 3 exit criteria: published-only indexing/retrieval, pgvector rebuild,
    confirmed graph relation attachment, compare/match semantics, and grounded RAG workflows.
    """
    import uuid

    from superwiki_core.application.errors import DomainServiceError
    from superwiki_core.application.indexing import (
        ensure_active_embedding_profile,
        rebuild_all_published_indexes,
        rebuild_product_version_index,
    )
    from superwiki_core.application.retrieval import unified_search
    from superwiki_core.domain.enums import RelationStatus
    from superwiki_core.infrastructure.db.models.product import ProductRelation
    from superwiki_core.infrastructure.providers.embedding import DeterministicHashEmbeddingProvider

    engine = create_engine_from_url(os.environ["SUPERWIKI_DATABASE_URL"])
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_db():
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db_session] = override_db
    try:
        async with session_factory() as setup_session:
            await seed_default_fields(setup_session)
            _, admin_key = await issue_credential(
                setup_session,
                credential_type=CredentialType.ADMIN_ACCOUNT,
                name="stage3-admin",
            )
            _, agent_key = await issue_credential(
                setup_session,
                credential_type=CredentialType.AGENT_API_KEY,
                name="stage3-agent",
                allowed_scopes={"actions": ["read_products"]},
            )
            await setup_session.commit()

        admin_headers = {"Authorization": f"Bearer {admin_key}"}
        agent_headers = {"Authorization": f"Bearer {agent_key}"}

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # Create and publish Product 1 (Stainless Pump)
            r1 = await client.post(
                "/api/v1/admin/products",
                headers=admin_headers,
                json={
                    "display_name": "304不锈钢工业离心水泵",
                    "model_code": "SW3-3000X",
                    "fields": [
                        {"field_key": "material", "value": "304不锈钢"},
                        {"field_key": "weight", "value": 1500, "unit": "g"},
                        {"field_key": "certifications", "value": ["ce", "iso9001"]},
                    ],
                },
            )
            p1_id, p1_vid = r1.json()["product_id"], r1.json()["version_id"]
            await client.post(f"/api/v1/admin/products/{p1_id}/versions/{p1_vid}/publish", headers=admin_headers)

            # Create and publish Product 2 (Aluminum Pump)
            r2 = await client.post(
                "/api/v1/admin/products",
                headers=admin_headers,
                json={
                    "display_name": "铝合金高压隔膜泵",
                    "model_code": "SW3-5000Y",
                    "fields": [
                        {"field_key": "material", "value": "铝合金"},
                        {"field_key": "weight", "value": 3.2, "unit": "kg"},
                    ],
                },
            )
            p2_id, p2_vid = r2.json()["product_id"], r2.json()["version_id"]
            await client.post(f"/api/v1/admin/products/{p2_id}/versions/{p2_vid}/publish", headers=admin_headers)

            # Create unpublished Draft Product 3 (must NEVER appear in search!)
            r3 = await client.post(
                "/api/v1/admin/products",
                headers=admin_headers,
                json={
                    "display_name": "草稿测试离心水泵",
                    "model_code": "SW3-DRAFT-999",
                    "fields": [{"field_key": "material", "value": "304不锈钢"}],
                },
            )
            p3_vid = r3.json()["version_id"]

            # Add confirmed graph relation on P1 + verify draft cannot be indexed
            provider = DeterministicHashEmbeddingProvider(dimensions=32)
            async with session_factory() as idx_session:
                idx_session.add(
                    ProductRelation(
                        product_version_id=uuid.UUID(p1_vid),
                        subject_id="SW3-3000X",
                        predicate="uses_accessory",
                        object_id="SEAL-KIT-304",
                        object_type="accessory",
                        status=RelationStatus.CONFIRMED.value,
                    )
                )
                profile = await ensure_active_embedding_profile(
                    idx_session,
                    profile_key="ci-hash-32",
                    provider="deterministic_hash",
                    model_name="hash-32",
                    dimensions=32,
                )
                with pytest.raises(DomainServiceError):
                    await rebuild_product_version_index(
                        idx_session,
                        product_version_id=uuid.UUID(p3_vid),
                        embedding_provider=provider,
                        embedding_profile=profile,
                    )

                indexed_count = await rebuild_all_published_indexes(
                    idx_session,
                    embedding_provider=provider,
                    embedding_profile=profile,
                )
                await idx_session.commit()
                assert indexed_count >= 2

                # Direct hybrid search with pgvector provider
                vec_search = await unified_search(
                    idx_session,
                    query="离心水泵",
                    strategy="hybrid_default",
                    embedding_provider=provider,
                )
                hit_models = [item["model_code"] for item in vec_search["items"]]
                assert "SW3-3000X" in hit_models
                assert "SW3-DRAFT-999" not in hit_models
                sw_hit = next(i for i in vec_search["items"] if i["model_code"] == "SW3-3000X")
                assert sw_hit["is_published"] is True
                assert any(rel["object_id"] == "SEAL-KIT-304" for rel in sw_hit["matched_relations"])

            # REST Search endpoint (SKU substring via pg_trgm)
            r_search = await client.post(
                "/api/v1/agent/search",
                headers=agent_headers,
                json={"query": "SW3-3000X", "strategy": "hybrid_default"},
            )
            assert r_search.status_code == 200
            assert any(item["model_code"] == "SW3-3000X" for item in r_search.json()["items"])

            # REST Compare endpoint
            r_cmp = await client.post(
                "/api/v1/agent/compare",
                headers=agent_headers,
                json={"product_ids": [p1_id, p2_id], "field_keys": ["weight", "certifications"]},
            )
            assert r_cmp.status_code == 200
            cmp_map = {row["field_key"]: row for row in r_cmp.json()["comparison"]}
            assert cmp_map["weight"]["status"] == "different"
            assert cmp_map["certifications"]["status"] == "missing"

            # REST Match endpoint (separates matched / unmatched / unknown)
            r_match = await client.post(
                "/api/v1/agent/match",
                headers=agent_headers,
                json={
                    "conditions": [
                        {"field_key": "weight", "op": "lte", "value": 2000, "unit": "g"},
                        {"field_key": "certifications", "op": "includes", "value": "ce"},
                    ]
                },
            )
            assert r_match.status_code == 200
            by_pid = {item["product_id"]: item for item in r_match.json()["items"]}
            assert len(by_pid[p1_id]["matched"]) == 2
            assert len(by_pid[p2_id]["unmatched"]) == 1
            assert len(by_pid[p2_id]["unknown"]) == 1

            # REST Preset RAG Workflow (factual + refusal + draft)
            r_qa = await client.post(
                "/api/v1/agent/workflows/product_qa/run",
                headers=agent_headers,
                json={"query": "离心水泵"},
            )
            assert r_qa.status_code == 200
            assert r_qa.json()["answer_type"] == "factual"
            assert len(r_qa.json()["citations"]) >= 1

            r_refuse = await client.post(
                "/api/v1/agent/workflows/product_qa/run",
                headers=agent_headers,
                json={"query": "完全不存在的外星飞船型号ZZZ999"},
            )
            assert r_refuse.status_code == 200
            assert r_refuse.json()["answer_type"] == "refusal"

            r_draft_wf = await client.post(
                "/api/v1/agent/workflows/customer_reply_draft/run",
                headers=agent_headers,
                json={"query": "SW3-3000X"},
            )
            assert r_draft_wf.status_code == 200
            assert r_draft_wf.json()["is_draft"] is True
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
