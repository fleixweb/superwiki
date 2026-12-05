"""Stage 1 core domain schema.

Revision ID: 0001_stage1_core_schema
Revises:
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_stage1_core_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")

    # 1. field_definitions
    op.create_table(
        "field_definitions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("field_key", sa.String(length=64), nullable=False),
        sa.Column("definition_version", sa.Integer(), nullable=False),
        sa.Column("group_key", sa.String(length=32), nullable=False),
        sa.Column("value_type", sa.String(length=32), nullable=False),
        sa.Column("lifecycle", sa.String(length=16), nullable=False),
        sa.Column("label_i18n", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("description_i18n", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("standard_unit", sa.String(length=32), nullable=True),
        sa.Column("default_display_unit", sa.String(length=32), nullable=True),
        sa.Column("options_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("schema_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("capabilities_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.UniqueConstraint("field_key", "definition_version", name="uq_field_definitions_key_ver"),
    )
    op.create_index("ix_field_definitions_field_key", "field_definitions", ["field_key"])

    # 2. product_field_plans
    op.create_table(
        "product_field_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("plan_key", sa.String(length=64), nullable=False),
        sa.Column("plan_version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("lifecycle", sa.String(length=16), nullable=False),
        sa.Column("config_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.UniqueConstraint("plan_key", "plan_version", name="uq_product_field_plans_key_ver"),
    )
    op.create_index("ix_product_field_plans_plan_key", "product_field_plans", ["plan_key"])

    # 3. assets
    op.create_table(
        "assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False, unique=True),
        sa.Column("original_filename", sa.String(length=256), nullable=True),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("scope_type", sa.String(length=16), nullable=False),
        sa.Column("website_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("channel_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("metadata_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    )
    op.create_index("ix_assets_sha256", "assets", ["sha256"])
    op.create_index("ix_assets_website_id", "assets", ["website_id"])
    op.create_index("ix_assets_channel_id", "assets", ["channel_id"])

    # 4. products
    op.create_table(
        "products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("product_code", sa.String(length=128), nullable=True, unique=True),
        sa.Column("current_published_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_products_current_published_version_id", "products", ["current_published_version_id"])

    # 5. product_versions
    op.create_table(
        "product_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("display_name", sa.String(length=256), nullable=False),
        sa.Column("model_code", sa.String(length=128), nullable=True),
        sa.Column("base_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("schema_snapshot_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_by", sa.String(length=128), nullable=True),
        sa.UniqueConstraint("product_id", "version_number", name="uq_product_versions_product_vernum"),
    )
    op.create_index("ix_product_versions_product_id", "product_versions", ["product_id"])
    op.create_index("ix_product_versions_status", "product_versions", ["status"])
    op.create_index("ix_product_versions_model_code", "product_versions", ["model_code"])
    op.execute(
        "CREATE INDEX ix_product_versions_model_code_trgm "
        "ON product_versions USING gin (model_code gin_trgm_ops);"
    )

    # 6. product_field_values
    op.create_table(
        "product_field_values",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "product_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("product_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "field_definition_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("field_definitions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("field_key", sa.String(length=64), nullable=False),
        sa.Column("value_type", sa.String(length=32), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("value_text", sa.Text(), nullable=True),
        sa.Column("value_num", sa.Float(), nullable=True),
        sa.Column("value_num_min", sa.Float(), nullable=True),
        sa.Column("value_num_max", sa.Float(), nullable=True),
        sa.Column("range_min_inclusive", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("range_max_inclusive", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("value_bool", sa.Boolean(), nullable=True),
        sa.Column("value_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("option_keys", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("display_unit", sa.String(length=32), nullable=True),
        sa.Column("standard_unit", sa.String(length=32), nullable=True),
        sa.Column(
            "asset_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("assets.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("locale_values_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("structured_value_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.UniqueConstraint("product_version_id", "field_key", name="uq_product_field_values_ver_key"),
    )
    op.create_index("ix_product_field_values_product_id", "product_field_values", ["product_id"])
    op.create_index("ix_product_field_values_product_version_id", "product_field_values", ["product_version_id"])
    op.create_index("ix_product_field_values_field_key", "product_field_values", ["field_key"])
    op.create_index("ix_product_field_values_value_num", "product_field_values", ["value_num"])

    # 7. knowledge_blocks
    op.create_table(
        "knowledge_blocks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "product_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("product_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("block_type", sa.String(length=32), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=256), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("structured_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("search_tsv", postgresql.TSVECTOR(), nullable=True),
        sa.Column("searchable", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("ai_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.create_index("ix_knowledge_blocks_product_version_id", "knowledge_blocks", ["product_version_id"])
    op.create_index("ix_knowledge_blocks_block_type", "knowledge_blocks", ["block_type"])
    op.create_index(
        "ix_knowledge_blocks_search_tsv",
        "knowledge_blocks",
        ["search_tsv"],
        postgresql_using="gin",
    )

    # 8. product_relations
    op.create_table(
        "product_relations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "product_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("product_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("subject_id", sa.String(length=128), nullable=False),
        sa.Column("predicate", sa.String(length=64), nullable=False),
        sa.Column("object_id", sa.String(length=128), nullable=False),
        sa.Column("object_type", sa.String(length=32), nullable=False),
        sa.Column("properties_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
    )
    op.create_index("ix_product_relations_product_version_id", "product_relations", ["product_version_id"])
    op.create_index("ix_product_relations_subject_id", "product_relations", ["subject_id"])
    op.create_index("ix_product_relations_predicate", "product_relations", ["predicate"])
    op.create_index("ix_product_relations_object_id", "product_relations", ["object_id"])

    # 9. websites
    op.create_table(
        "websites",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("site_key", sa.String(length=64), nullable=False, unique=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("allowed_domains", postgresql.ARRAY(sa.String(length=256)), nullable=False),
        sa.Column("default_language", sa.String(length=16), nullable=False),
        sa.Column("brand_config_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )

    # 10. chat_channels
    op.create_table(
        "chat_channels",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "website_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("websites.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("channel_key", sa.String(length=64), nullable=False, unique=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("knowledge_scope_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("retrieval_policy_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("answer_policy_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("daily_token_budget", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.create_index("ix_chat_channels_website_id", "chat_channels", ["website_id"])

    # 11. credentials
    op.create_table(
        "credentials",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("credential_type", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("key_prefix", sa.String(length=16), nullable=False),
        sa.Column("secret_hash", sa.String(length=256), nullable=False, unique=True),
        sa.Column(
            "website_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("websites.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "channel_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("chat_channels.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("allowed_scopes_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_credentials_credential_type", "credentials", ["credential_type"])
    op.create_index("ix_credentials_key_prefix", "credentials", ["key_prefix"])

    # 12. change_proposals
    op.create_table(
        "change_proposals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "base_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("product_versions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("proposed_changes_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("diff_preview_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("created_by_credential_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("confirmed_by", sa.String(length=128), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_version_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index("ix_change_proposals_product_id", "change_proposals", ["product_id"])
    op.create_index("ix_change_proposals_status", "change_proposals", ["status"])

    # 13. confirm_tokens
    op.create_table(
        "confirm_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "proposal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("change_proposals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("target_product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("base_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
    )

    # 14. idempotency_records
    op.create_table(
        "idempotency_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False, unique=True),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=False),
        sa.Column("response_body_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )

    # 15. audit_logs
    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_type", sa.String(length=32), nullable=False),
        sa.Column("credential_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("website_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("channel_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.String(length=128), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("outcome", sa.String(length=24), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("metadata_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    )
    op.create_index("ix_audit_logs_occurred_at", "audit_logs", ["occurred_at"])
    op.create_index("ix_audit_logs_resource_type", "audit_logs", ["resource_type"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])


def downgrade() -> None:
    for table in [
        "audit_logs",
        "idempotency_records",
        "confirm_tokens",
        "change_proposals",
        "credentials",
        "chat_channels",
        "websites",
        "product_relations",
        "knowledge_blocks",
        "product_field_values",
        "product_versions",
        "products",
        "assets",
        "product_field_plans",
        "field_definitions",
    ]:
        op.drop_table(table)
