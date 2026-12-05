from __future__ import annotations

import pytest

from superwiki_core.domain.enums import FieldGroup, FieldValueType
from superwiki_core.domain.fields import (
    FieldValidationError,
    compare_field_values,
    is_definition_change_compatible,
    validate_and_normalize_value,
)
from superwiki_core.domain.proposals import build_diff_preview, compute_proposal_content_hash
from superwiki_core.domain.units import UnitConversionError, convert_to_standard
from superwiki_core.seed.loader import load_default_field_specs


def test_default_field_seed_covers_all_seven_groups() -> None:
    specs = load_default_field_specs()
    assert len(specs) == 53

    keys = [s["field_key"] for s in specs]
    assert len(keys) == len(set(keys)), "Duplicate field_key in default_fields.json"

    groups_present = {FieldGroup(s["group_key"]) for s in specs}
    assert groups_present == set(FieldGroup)

    for spec in specs:
        FieldValueType(spec["value_type"])
        assert "zh" in spec["label_i18n"] and "en" in spec["label_i18n"]


def test_unit_conversion_and_guards() -> None:
    res = convert_to_standard(1.5, "kW", "W")
    assert res.standard_value == pytest.approx(1500.0)
    assert res.converted is True

    res_weight = convert_to_standard(500, "g", "kg")
    assert res_weight.standard_value == pytest.approx(0.5)

    with pytest.raises(UnitConversionError):
        convert_to_standard(10, None, "kg")

    with pytest.raises(UnitConversionError):
        convert_to_standard(10, "kg", "mm")


def test_field_definition_compatibility_rules() -> None:
    assert is_definition_change_compatible(FieldValueType.TEXT, FieldValueType.TEXT)
    assert is_definition_change_compatible(FieldValueType.TEXT, FieldValueType.LONG_TEXT)
    assert not is_definition_change_compatible(FieldValueType.TEXT, FieldValueType.NUMBER)
    assert not is_definition_change_compatible(FieldValueType.SINGLE_SELECT, FieldValueType.MULTI_SELECT)
    assert not is_definition_change_compatible(FieldValueType.NUMBER, FieldValueType.PARAMETER_TABLE)


def test_dynamic_field_validation_and_comparison() -> None:
    # Unit conversion & comparison
    p1_power = validate_and_normalize_value(FieldValueType.NUMBER, 1.5, unit="kW", standard_unit="W")
    p2_power = validate_and_normalize_value(FieldValueType.NUMBER, 1500, unit="W", standard_unit="W")
    cmp = compare_field_values(p1_power, p2_power)
    assert cmp["status"] == "same"
    assert cmp["unit_converted"] is True

    # Missing value is explicitly "missing", never a defect
    cmp_missing = compare_field_values(p1_power, None)
    assert cmp_missing["status"] == "missing"

    # Incompatible types
    text_val = validate_and_normalize_value(
        FieldValueType.TEXT,
        {"zh": "不锈钢", "en": "Stainless Steel"},
    )
    assert text_val.value_text == "不锈钢"
    assert text_val.locale_values == {"zh": "不锈钢", "en": "Stainless Steel"}
    assert compare_field_values(p1_power, text_val)["status"] == "incomparable"

    # Range validation
    with pytest.raises(FieldValidationError):
        validate_and_normalize_value(
            FieldValueType.RANGE,
            {"min": 240, "max": 110, "unit": "V"},
            standard_unit="V",
        )

    # Option key validation
    multi = validate_and_normalize_value(
        FieldValueType.MULTI_SELECT,
        ["ce", "rohs", "ce"],
        allowed_option_keys={"ce", "ul", "rohs"},
    )
    assert multi.option_keys == ["ce", "rohs"]
    with pytest.raises(FieldValidationError):
        validate_and_normalize_value(
            FieldValueType.SINGLE_SELECT,
            "unknown_cert",
            allowed_option_keys={"ce", "ul"},
        )


def test_proposal_hash_and_diff_preview() -> None:
    changes = [
        {"field_key": "rated_power", "action": "set", "value": 2000, "unit": "W"},
        {"field_key": "brand", "action": "set", "value": "SuperPump"},
        {"field_key": "legacy_note", "action": "remove"},
    ]
    h1 = compute_proposal_content_hash("prod-1", "ver-1", changes)
    h2 = compute_proposal_content_hash("prod-1", "ver-1", changes)
    assert h1 == h2 and len(h1) == 64

    diff = build_diff_preview(
        current_fields={"rated_power": 1500, "legacy_note": "old"},
        proposed_changes=changes,
    )
    by_key = {item["field_key"]: item for item in diff}
    assert by_key["rated_power"]["change_type"] == "modified"
    assert by_key["brand"]["change_type"] == "added"
    assert by_key["legacy_note"]["change_type"] == "removed"
