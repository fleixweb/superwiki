from __future__ import annotations

import os
import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from superwiki_core.api import admin, agent, mcp_server
from superwiki_core.application.assets import (
    format_asset_ref,
    ingest_image_bytes,
    normalize_image_refs,
)
from superwiki_core.application.auth import ActorContext, issue_credential
from superwiki_core.application.errors import DomainServiceError
from superwiki_core.application.fields import create_field_definition
from superwiki_core.application.importing import (
    batch_review_import_candidates,
    push_external_import_candidates,
)
from superwiki_core.application.indexing import (
    ensure_active_embedding_profile,
    rebuild_product_version_index,
)
from superwiki_core.application.products import (
    create_product_draft,
    get_published_product_detail,
    publish_product_version,
)
from superwiki_core.application.proposals import (
    confirm_proposal_and_publish,
    create_change_proposal,
)
from superwiki_core.application.retrieval import unified_search
from superwiki_core.config import settings
from superwiki_core.domain.enums import CredentialType, FieldGroup, FieldValueType
from superwiki_core.infrastructure.db.models.importing import ImportCandidate
from superwiki_core.infrastructure.db.models.product import Asset, ProductRelation
from superwiki_core.infrastructure.db.session import create_engine_from_url, get_db_session
from superwiki_core.infrastructure.providers import selector
from superwiki_core.infrastructure.providers.selector import EmbeddingSelection
from superwiki_core.infrastructure.storage import LocalFileStorage
from superwiki_core.main import app
from superwiki_core.seed.loader import seed_default_fields

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        os.environ.get("RUN_PG_INTEGRATION") != "1",
        reason="Requires an isolated PostgreSQL integration database.",
    ),
]
ADMIN = ActorContext(actor_type="admin")


@pytest_asyncio.fixture
async def database(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    monkeypatch.setattr(settings, "embedding_mode", "none")
    monkeypatch.setattr(selector, "_overrides_loaded", True)
    selector.reset_embedding_selection_cache()
    engine = create_engine_from_url(os.environ["SUPERWIKI_DATABASE_URL"])
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)

    async def override_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db
    try:
        async with factory() as session:
            await seed_default_fields(session)
            await session.commit()
        yield factory
    finally:
        app.dependency_overrides.pop(get_db_session, None)
        selector.reset_embedding_selection_cache()
        await engine.dispose()


async def published_product(session, fields=None):
    product, version = await create_product_draft(
        session,
        actor=ADMIN,
        display_name="Review regression product",
        model_code="REG-" + uuid.uuid4().hex,
        fields=fields or [],
    )
    await publish_product_version(
        session, actor=ADMIN, product_id=product.id, version_id=version.id
    )
    return product, version


@pytest.mark.parametrize("scope", [[], [str(uuid.UUID(int=1))]])
async def test_proposal_rejects_product_outside_scope_in_service_and_http(database, scope):
    async with database() as session:
        product, version = await published_product(session)
        scopes = {"actions": ["propose_changes"], "product_ids": scope}
        _, key = await issue_credential(
            session,
            credential_type=CredentialType.AGENT_API_KEY,
            name="restricted-proposal-agent",
            allowed_scopes=scopes,
        )
        await session.commit()
        payload = {
            "product_id": str(product.id),
            "base_version_id": str(version.id),
            "summary": "Out of scope",
            "proposed_changes": [{"field_key": "material", "action": "set", "value": "steel"}],
        }
        with pytest.raises(DomainServiceError) as caught:
            await create_change_proposal(
                session,
                actor=ActorContext(actor_type="agent", allowed_scopes=scopes),
                **{**payload, "product_id": product.id, "base_version_id": version.id},
            )
        assert (caught.value.status_code, caught.value.code) == (403, "SCOPE_DENIED")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/agent/proposals",
            headers={"Authorization": f"Bearer {key}"},
            json=payload,
        )
    assert response.status_code == 403
    assert response.json()["code"] == "SCOPE_DENIED"


@pytest.mark.parametrize("action", ["set", "remove"])
async def test_agent_cannot_propose_internal_field_changes(database, action):
    async with database() as session:
        field_key = "private_" + uuid.uuid4().hex
        await create_field_definition(
            session,
            actor=ADMIN,
            field_key=field_key,
            group_key=FieldGroup.COMMERCIAL,
            value_type=FieldValueType.TEXT,
            label_i18n={"en": "Private cost"},
            capabilities={"visibility": "internal_only"},
        )
        product, version = await published_product(
            session, [{"field_key": field_key, "value": "PRIVATE_FIXTURE"}]
        )
        scopes = {"actions": ["propose_changes"], "product_ids": [str(product.id)]}
        _, key = await issue_credential(
            session,
            credential_type=CredentialType.AGENT_API_KEY,
            name="internal-field-agent",
            allowed_scopes=scopes,
        )
        await session.commit()
        payload = {
            "product_id": str(product.id),
            "base_version_id": str(version.id),
            "summary": "Change private field",
            "proposed_changes": [
                {"field_key": field_key, "action": action, "value": "replacement"}
            ],
        }
        with pytest.raises(DomainServiceError) as caught:
            await create_change_proposal(
                session,
                actor=ActorContext(actor_type="agent", allowed_scopes=scopes),
                **{**payload, "product_id": product.id, "base_version_id": version.id},
            )
        assert (caught.value.status_code, caught.value.code) == (403, "SCOPE_DENIED")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/agent/proposals", headers={"Authorization": f"Bearer {key}"}, json=payload
        )
    assert response.status_code == 403
    assert "PRIVATE_FIXTURE" not in response.text


async def test_public_image_proposal_preview_excludes_internal_gallery_items(database):
    async with database() as session:
        private_ref = {
            "asset_id": str(uuid.uuid4()),
            "role": "catalog_card",
            "visibility": "internal_only",
        }
        public_ref = {
            "asset_id": str(uuid.uuid4()),
            "role": "product_photo",
            "visibility": "public",
        }
        product, version = await published_product(
            session,
            [
                {
                    "field_key": "images",
                    "value": {
                        "asset_id": private_ref["asset_id"],
                        "items": [private_ref, public_ref],
                    },
                }
            ],
        )
        proposal = await create_change_proposal(
            session,
            actor=ActorContext(actor_type="agent", allowed_scopes={"actions": ["propose_changes"]}),
            product_id=product.id,
            base_version_id=version.id,
            summary="Public image update",
            proposed_changes=[
                {
                    "field_key": "images",
                    "action": "set",
                    "value": {"asset_id": public_ref["asset_id"], "items": [public_ref]},
                }
            ],
        )
        assert proposal.diff_preview_jsonb[0]["before"] == {
            "asset_id": public_ref["asset_id"],
            "items": [public_ref],
        }


@pytest.mark.parametrize("gallery", [False, True])
async def test_tightened_asset_is_hidden_from_stale_public_refs_and_proposal(database, gallery):
    storage = LocalFileStorage()
    image_bytes = b"\x89PNG\r\n\x1a\n" + uuid.uuid4().bytes
    async with database() as session:
        asset = await ingest_image_bytes(
            session, storage=storage, filename="public.png", data=image_bytes
        )
        public_ref = format_asset_ref(asset)
        image_value = (
            {"asset_id": str(asset.id), "items": [public_ref]} if gallery else public_ref
        )
        product, version = await published_product(
            session, [{"field_key": "images", "value": image_value}]
        )
        await ingest_image_bytes(
            session, storage=storage, filename="private.png", data=image_bytes, role="catalog_card"
        )
        await session.commit()
        session.expunge_all()
        detail = await get_published_product_detail(session, product_id=product.id)
        assert "images" not in detail["fields"]
        proposal = await create_change_proposal(
            session,
            actor=ActorContext(actor_type="agent", allowed_scopes={"actions": ["propose_changes"]}),
            product_id=product.id,
            base_version_id=version.id,
            summary="Remove image",
            proposed_changes=[{"field_key": "images", "action": "remove"}],
        )
        assert proposal.diff_preview_jsonb == []


async def test_proposal_publish_preserves_relation_properties_without_aliasing(database):
    async with database() as session:
        product, version = await published_product(session)
        relation = ProductRelation(
            product_version_id=version.id,
            subject_id=version.model_code,
            predicate="uses_accessory",
            object_id="SEAL",
            object_type="accessory",
            status="confirmed",
            properties_jsonb={"conditions": {"temperature": [10, 40]}},
        )
        session.add(relation)
        proposal = await create_change_proposal(
            session,
            actor=ADMIN,
            product_id=product.id,
            base_version_id=version.id,
            summary="Update material",
            proposed_changes=[{"field_key": "material", "action": "set", "value": "steel"}],
        )
        _, new_version = await confirm_proposal_and_publish(
            session, actor=ADMIN, proposal_id=proposal.id
        )
        cloned = await session.scalar(
            select(ProductRelation).where(ProductRelation.product_version_id == new_version.id)
        )
        assert cloned is not None
        assert cloned.properties_jsonb == {"conditions": {"temperature": [10, 40]}}
        cloned.properties_jsonb["conditions"]["temperature"].append(50)
        assert relation.properties_jsonb == {"conditions": {"temperature": [10, 40]}}


async def test_batch_review_commits_valid_candidates_around_failed_savepoint(database):
    async with database() as session:
        job, _, _ = await push_external_import_candidates(
            session,
            actor=ADMIN,
            source_type="structured_json",
            source_label="Savepoint regression",
            products=[
                {"display_name": "Good before", "fields": []},
                {
                    "display_name": "Bad candidate",
                    "fields": [{"field_key": "unregistered_field", "value": "bad"}],
                },
                {"display_name": "Good after", "fields": []},
            ],
        )
        await session.commit()
        job_id = job.id
    async with database() as session:
        result = await batch_review_import_candidates(
            session, actor=ADMIN, job_id=job_id, skip_flagged=False
        )
        await session.commit()
    assert (result["approved_count"], result["failed_count"], result["remaining_pending"]) == (
        2,
        1,
        1,
    )
    assert result["errors"][0]["display_name"] == "Bad candidate"
    async with database() as session:
        statuses = list(
            (
                await session.scalars(
                    select(ImportCandidate.review_status)
                    .where(ImportCandidate.import_job_id == job_id)
                    .order_by(ImportCandidate.candidate_index)
                )
            ).all()
        )
    assert statuses == ["approved", "pending", "approved"]


@pytest.mark.parametrize("reuse", ["digest", "asset_id", "visibility"])
async def test_reused_private_image_stays_private_in_storage_and_http(database, reuse):
    storage = LocalFileStorage()
    image_bytes = b"\x89PNG\r\n\x1a\n" + uuid.uuid4().bytes
    async with database() as session:
        asset = await ingest_image_bytes(
            session, storage=storage, filename="fixture.png", data=image_bytes
        )
        asset_id = asset.id
        await session.commit()
        if reuse == "digest":
            reused = await ingest_image_bytes(
                session, storage=storage, filename="same.png", data=image_bytes, role="catalog_card"
            )
            assert reused.id == asset_id
        else:
            request = {"asset_id": str(asset_id), "role": "catalog_card"}
            if reuse == "visibility":
                request = {"asset_id": str(asset_id), "visibility": "internal_only"}
            refs = await normalize_image_refs(session, storage=storage, raw_images=[request])
            assert refs[0]["visibility"] == "internal_only"
        _, key = await issue_credential(
            session, credential_type=CredentialType.ADMIN_ACCOUNT, name="private-image-admin"
        )
        await session.commit()
    async with database() as session:
        persisted = await session.get(Asset, asset_id)
        assert persisted.metadata_jsonb["visibility"] == "internal_only"
        public_request = await ingest_image_bytes(
            session, storage=storage, filename="same.png", data=image_bytes, role="product_photo"
        )
        assert (
            format_asset_ref(public_request, visibility="public")["visibility"] == "internal_only"
        )
        await session.commit()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        anonymous = await client.get(f"/api/v1/assets/{asset_id}")
        authorized = await client.get(
            f"/api/v1/assets/{asset_id}", headers={"Authorization": f"Bearer {key}"}
        )
    assert anonymous.status_code == 401
    assert authorized.status_code == 200
    assert authorized.content == image_bytes
    assert authorized.headers["cache-control"] == "private, no-store"


class FixtureEmbedding:
    dimensions = 32

    def __init__(self, returned_dimensions=32):
        self.returned_dimensions = returned_dimensions
        self.calls = 0

    async def embed_texts(self, texts):
        self.calls += 1
        return [[0.1] * self.returned_dimensions for _ in texts]


async def indexed_product(session):
    product, version = await published_product(session)
    profile_key = "review:" + uuid.uuid4().hex
    profile = await ensure_active_embedding_profile(
        session, profile_key=profile_key, provider="fixture", model_name="old-model", dimensions=32
    )
    await rebuild_product_version_index(
        session,
        product_version_id=version.id,
        embedding_provider=FixtureEmbedding(),
        embedding_profile=profile,
    )
    await session.commit()
    return product, version, profile_key


async def test_vector_sql_failure_preserves_keyword_results_and_transaction(database):
    async with database() as session:
        product, version, profile_key = await indexed_product(session)
        result = await unified_search(
            session,
            query=version.model_code,
            allowed_product_ids={product.id},
            embedding_provider=FixtureEmbedding(returned_dimensions=33),
            embedding_profile_key=profile_key,
        )
        assert result["items"][0]["product_id"] == str(product.id)
        assert await session.scalar(text("SELECT 1")) == 1
        await session.commit()


@pytest.mark.parametrize("entrypoint", ["admin", "agent", "mcp"])
async def test_workflow_does_not_query_old_model_with_same_dimensions(
    database, monkeypatch, entrypoint
):
    async with database() as session:
        await indexed_product(session)
        await session.commit()
    provider = FixtureEmbedding()
    selection = EmbeddingSelection(provider, "new-model-32", "fixture", "new-model", 32)
    for module in (admin, agent, mcp_server):
        monkeypatch.setattr(module, "get_embedding_selection", lambda: selection)
    monkeypatch.setattr(mcp_server, "async_session_factory", database)
    if entrypoint == "mcp":
        result = await mcp_server.run_workflow("product_qa", "UNFINDABLE" + uuid.uuid4().hex)
    else:
        async with database() as session:
            if entrypoint == "admin":
                result = await admin.admin_run_workflow(
                    "product_qa",
                    admin.AdminWorkflowPayload(query="UNFINDABLE" + uuid.uuid4().hex),
                    session,
                    ADMIN,
                )
            else:
                actor = ActorContext(
                    actor_type="agent", allowed_scopes={"actions": ["read_products"]}
                )
                result = await agent.run_workflow_endpoint(
                    "product_qa",
                    agent.WorkflowRunPayload(query="UNFINDABLE" + uuid.uuid4().hex),
                    session,
                    actor,
                )
    assert result["answer_type"] == "refusal"
    assert result["citations"] == []
    assert provider.calls == 0
