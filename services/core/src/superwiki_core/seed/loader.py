from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.domain.enums import LifecycleStatus
from superwiki_core.infrastructure.db.models.field import FieldDefinition

SEED_FILE = Path(__file__).parent / "default_fields.json"


def load_default_field_specs() -> list[dict[str, Any]]:
    return json.loads(SEED_FILE.read_text(encoding="utf-8"))


async def seed_default_fields(session: AsyncSession) -> int:
    """Idempotently insert default foreign-trade field definitions (v1)."""
    specs = load_default_field_specs()
    existing_keys = set(
        (
            await session.scalars(
                select(FieldDefinition.field_key).where(FieldDefinition.definition_version == 1)
            )
        ).all()
    )

    inserted = 0
    for spec in specs:
        if spec["field_key"] in existing_keys:
            continue
        session.add(
            FieldDefinition(
                field_key=spec["field_key"],
                definition_version=1,
                group_key=spec["group_key"],
                value_type=spec["value_type"],
                lifecycle=LifecycleStatus.ACTIVE.value,
                label_i18n=spec.get("label_i18n", {}),
                description_i18n=spec.get("description_i18n", {}),
                standard_unit=spec.get("standard_unit"),
                default_display_unit=spec.get("default_display_unit"),
                options_jsonb=spec.get("options", []),
                schema_jsonb=spec.get("schema", {}),
                capabilities_jsonb=spec.get("capabilities", {}),
                sort_order=spec.get("sort_order", 100),
            )
        )
        inserted += 1

    await session.flush()
    return inserted
