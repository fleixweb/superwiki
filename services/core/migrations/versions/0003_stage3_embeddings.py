"""Stage 3 embedding profiles and knowledge embeddings.

Revision ID: 0003_stage3_embeddings
Revises: 0002_stage2_import_and_tasks
Create Date: 2026-12-04
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0003_stage3_embeddings"
down_revision: str | Sequence[str] | None = "0002_stage2_import_and_tasks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "embedding_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("profile_key", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.UniqueConstraint("profile_key", name="uq_embedding_profiles_key"),
    )
    op.create_index("ix_embedding_profiles_profile_key", "embedding_profiles", ["profile_key"])
    op.create_index("ix_embedding_profiles_is_active", "embedding_profiles", ["is_active"])

    op.create_table(
        "knowledge_embeddings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "profile_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("embedding_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("product_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "knowledge_block_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_blocks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("embedding", Vector(), nullable=False),
        sa.UniqueConstraint("profile_id", "knowledge_block_id", name="uq_knowledge_embeddings_prof_blk"),
    )
    op.create_index("ix_knowledge_embeddings_profile_id", "knowledge_embeddings", ["profile_id"])
    op.create_index("ix_knowledge_embeddings_product_id", "knowledge_embeddings", ["product_id"])
    op.create_index("ix_knowledge_embeddings_product_version_id", "knowledge_embeddings", ["product_version_id"])


def downgrade() -> None:
    op.drop_table("knowledge_embeddings")
    op.drop_table("embedding_profiles")
