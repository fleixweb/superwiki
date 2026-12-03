from __future__ import annotations

import hashlib
import json
from typing import Any


def compute_proposal_content_hash(
    product_id: str,
    base_version_id: str,
    proposed_changes: list[dict[str, Any]],
) -> str:
    """Compute a deterministic SHA-256 hash over immutable proposal payload."""
    canonical = json.dumps(
        {
            "product_id": str(product_id),
            "base_version_id": str(base_version_id),
            "proposed_changes": proposed_changes,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_diff_preview(
    current_fields: dict[str, Any],
    proposed_changes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build deterministic field-level diff preview for admin confirmation UI."""
    diffs: list[dict[str, Any]] = []
    for change in proposed_changes:
        field_key = change["field_key"]
        action = change["action"]
        old_val = current_fields.get(field_key)

        if action == "remove":
            if field_key in current_fields:
                diffs.append(
                    {
                        "field_key": field_key,
                        "change_type": "removed",
                        "before": old_val,
                        "after": None,
                    }
                )
            continue

        new_val = change.get("value")
        if field_key not in current_fields:
            change_type = "added"
        elif old_val == new_val:
            change_type = "unchanged"
        else:
            change_type = "modified"

        diffs.append(
            {
                "field_key": field_key,
                "change_type": change_type,
                "before": old_val,
                "after": new_val,
                "unit": change.get("unit"),
            }
        )
    return diffs
