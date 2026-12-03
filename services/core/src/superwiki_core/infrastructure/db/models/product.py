from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column

from superwiki_core.domain.enums import AssetScopeType, ProductVersionStatus, RelationStatus
from superwiki_core.infrastructure.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Asset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "assets"

    storage_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    original_filename: Mapped[str | None] = mapped_column(String(256), nullable=True)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    scope_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=AssetScopeType.INSTANCE.value,
    )
    website_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    channel_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    metadata_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class Product(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "products"

    product_code: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True, index=True)
    current_published_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
        index=True,
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProductVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "product_versions"
    __table_args__ = (
        UniqueConstraint("product_id", "version_number", name="uq_product_versions_product_vernum"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=ProductVersionStatus.DRAFT.value,
        index=True,
    )
    display_name: Mapped[str] = mapped_column(String(256), nullable=False)
    model_code: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    base_version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    schema_snapshot_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_by: Mapped[str | None] = mapped_column(String(128), nullable=True)


class ProductFieldValue(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "product_field_values"
    __table_args__ = (
        UniqueConstraint("product_version_id", "field_key", name="uq_product_field_values_ver_key"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    product_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("product_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_definition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("field_definitions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    field_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    value_type: Mapped[str] = mapped_column(String(32), nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    value_num: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    value_num_min: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    value_num_max: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    range_min_inclusive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    range_max_inclusive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    value_bool: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    value_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    option_keys: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)

    display_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    standard_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="RESTRICT"),
        nullable=True,
    )
    locale_values_jsonb: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False, default=dict)
    structured_value_jsonb: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class KnowledgeBlock(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "knowledge_blocks"
    __table_args__ = (
        Index("ix_knowledge_blocks_search_tsv", "search_tsv", postgresql_using="gin"),
    )

    product_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("product_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    block_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="zh")
    title: Mapped[str | None] = mapped_column(String(256), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    structured_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    search_tsv: Mapped[str | None] = mapped_column(TSVECTOR, nullable=True)
    searchable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ProductRelation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "product_relations"

    product_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("product_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subject_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    predicate: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    object_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    object_type: Mapped[str] = mapped_column(String(32), nullable=False, default="entity")
    properties_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=RelationStatus.CANDIDATE.value,
        index=True,
    )
