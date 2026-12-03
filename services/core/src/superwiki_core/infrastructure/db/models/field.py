from __future__ import annotations

from typing import Any

from sqlalchemy import Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from superwiki_core.domain.enums import FieldGroup, FieldValueType, LifecycleStatus
from superwiki_core.infrastructure.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class FieldDefinition(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "field_definitions"
    __table_args__ = (
        UniqueConstraint("field_key", "definition_version", name="uq_field_definitions_key_ver"),
    )

    field_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    definition_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    group_key: Mapped[str] = mapped_column(String(32), nullable=False, default=FieldGroup.ATTRIBUTES.value)
    value_type: Mapped[str] = mapped_column(String(32), nullable=False, default=FieldValueType.TEXT.value)
    lifecycle: Mapped[str] = mapped_column(String(16), nullable=False, default=LifecycleStatus.ACTIVE.value)

    label_i18n: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False, default=dict)
    description_i18n: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False, default=dict)
    standard_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    default_display_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    options_jsonb: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    schema_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    capabilities_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=100)


class ProductFieldPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "product_field_plans"
    __table_args__ = (
        UniqueConstraint("plan_key", "plan_version", name="uq_product_field_plans_key_ver"),
    )

    plan_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    plan_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    lifecycle: Mapped[str] = mapped_column(String(16), nullable=False, default=LifecycleStatus.ACTIVE.value)
    config_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
