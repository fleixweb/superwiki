from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from superwiki_core.domain.enums import FieldValueType
from superwiki_core.domain.units import UnitConversionError, convert_to_standard


class FieldValidationError(ValueError):
    """Raised when a dynamic field value violates its field definition."""


@dataclass(frozen=True)
class NormalizedFieldValue:
    value_type: FieldValueType
    value_text: str | None = None
    value_num: float | None = None
    value_num_min: float | None = None
    value_num_max: float | None = None
    range_min_inclusive: bool = True
    range_max_inclusive: bool = True
    value_bool: bool | None = None
    value_date: datetime | None = None
    option_keys: list[str] | None = None
    display_unit: str | None = None
    standard_unit: str | None = None
    locale_values: dict[str, str] | None = None
    structured_value: dict[str, Any] | None = None


def is_definition_change_compatible(old_type: FieldValueType, new_type: FieldValueType) -> bool:
    """Only identical types or text -> long_text widening can be updated in place.

    All other type transitions must create a new FieldDefinition version.
    """
    if old_type == new_type:
        return True
    return old_type == FieldValueType.TEXT and new_type == FieldValueType.LONG_TEXT


def validate_and_normalize_value(
    value_type: FieldValueType,
    raw_value: Any,
    *,
    unit: str | None = None,
    standard_unit: str | None = None,
    allowed_option_keys: set[str] | None = None,
) -> NormalizedFieldValue:
    if value_type in (FieldValueType.TEXT, FieldValueType.LONG_TEXT, FieldValueType.URL):
        if isinstance(raw_value, dict):
            if not all(isinstance(k, str) and isinstance(v, str) for k, v in raw_value.items()):
                raise FieldValidationError("Multilingual text value must map locale string to string.")
            primary = raw_value.get("zh") or raw_value.get("en") or next(iter(raw_value.values()), "")
            return NormalizedFieldValue(
                value_type=value_type,
                value_text=primary,
                locale_values=dict(raw_value),
            )
        if not isinstance(raw_value, str):
            raise FieldValidationError(f"{value_type.value} requires string or locale map.")
        return NormalizedFieldValue(value_type=value_type, value_text=raw_value, locale_values={})

    if value_type == FieldValueType.NUMBER:
        if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
            raise FieldValidationError("number field requires numeric value.")
        try:
            conv = convert_to_standard(float(raw_value), unit, standard_unit)
        except UnitConversionError as exc:
            raise FieldValidationError(str(exc)) from exc
        return NormalizedFieldValue(
            value_type=value_type,
            value_num=conv.standard_value,
            display_unit=conv.display_unit or None,
            standard_unit=conv.standard_unit or None,
        )

    if value_type == FieldValueType.RANGE:
        if not isinstance(raw_value, dict):
            raise FieldValidationError("range field requires dict with min/max keys.")
        raw_min = raw_value.get("min")
        raw_max = raw_value.get("max")
        if raw_min is None and raw_max is None:
            raise FieldValidationError("range field requires at least min or max.")
        range_unit = raw_value.get("unit", unit)
        std_min: float | None = None
        std_max: float | None = None
        final_std_unit = standard_unit
        final_disp_unit = range_unit
        try:
            if raw_min is not None:
                c_min = convert_to_standard(float(raw_min), range_unit, standard_unit)
                std_min = c_min.standard_value
                final_std_unit = c_min.standard_unit or None
                final_disp_unit = c_min.display_unit or None
            if raw_max is not None:
                c_max = convert_to_standard(float(raw_max), range_unit, standard_unit)
                std_max = c_max.standard_value
                final_std_unit = c_max.standard_unit or None
                final_disp_unit = c_max.display_unit or None
        except (UnitConversionError, TypeError, ValueError) as exc:
            raise FieldValidationError(str(exc)) from exc

        if std_min is not None and std_max is not None and std_min > std_max:
            raise FieldValidationError("range min cannot exceed range max.")

        return NormalizedFieldValue(
            value_type=value_type,
            value_num_min=std_min,
            value_num_max=std_max,
            range_min_inclusive=bool(raw_value.get("min_inclusive", True)),
            range_max_inclusive=bool(raw_value.get("max_inclusive", True)),
            display_unit=final_disp_unit,
            standard_unit=final_std_unit,
        )

    if value_type == FieldValueType.BOOLEAN:
        if not isinstance(raw_value, bool):
            raise FieldValidationError("boolean field requires bool value.")
        return NormalizedFieldValue(value_type=value_type, value_bool=raw_value)

    if value_type == FieldValueType.SINGLE_SELECT:
        if not isinstance(raw_value, str) or not raw_value:
            raise FieldValidationError("single_select requires non-empty option_key string.")
        if allowed_option_keys is not None and raw_value not in allowed_option_keys:
            raise FieldValidationError(f"Invalid option_key '{raw_value}'.")
        return NormalizedFieldValue(value_type=value_type, option_keys=[raw_value])

    if value_type == FieldValueType.MULTI_SELECT:
        if not isinstance(raw_value, list) or not all(isinstance(k, str) and k for k in raw_value):
            raise FieldValidationError("multi_select requires list of option_key strings.")
        deduped = sorted(set(raw_value))
        if allowed_option_keys is not None:
            invalid = [k for k in deduped if k not in allowed_option_keys]
            if invalid:
                raise FieldValidationError(f"Invalid option_keys: {invalid}")
        return NormalizedFieldValue(value_type=value_type, option_keys=deduped)

    if value_type == FieldValueType.DATE:
        if isinstance(raw_value, datetime):
            dt = raw_value
        elif isinstance(raw_value, str):
            try:
                dt = datetime.fromisoformat(raw_value)
            except ValueError as exc:
                raise FieldValidationError(f"Invalid ISO date string: {raw_value}") from exc
        else:
            raise FieldValidationError("date field requires datetime or ISO string.")
        return NormalizedFieldValue(value_type=value_type, value_date=dt)

    if value_type in (FieldValueType.STRUCTURED_RECORD, FieldValueType.PARAMETER_TABLE):
        if not isinstance(raw_value, dict):
            raise FieldValidationError(f"{value_type.value} requires structured dict payload.")
        return NormalizedFieldValue(value_type=value_type, structured_value=raw_value)

    if value_type in (FieldValueType.IMAGE, FieldValueType.FILE):
        if not isinstance(raw_value, dict):
            raise FieldValidationError(f"{value_type.value} requires asset reference dict.")
        has_single = isinstance(raw_value.get("asset_id"), str) and bool(raw_value["asset_id"])
        items = raw_value.get("items")
        has_gallery = (
            isinstance(items, list)
            and len(items) > 0
            and all(isinstance(it, dict) and isinstance(it.get("asset_id"), str) and bool(it["asset_id"]) for it in items)
        )
        if not (has_single or has_gallery):
            raise FieldValidationError(
                f"{value_type.value} requires asset_id or non-empty items list with asset_id."
            )
        return NormalizedFieldValue(value_type=value_type, structured_value=raw_value)

    raise FieldValidationError(f"Unsupported field value type: {value_type}")


def compare_field_values(
    left: NormalizedFieldValue | None,
    right: NormalizedFieldValue | None,
) -> dict[str, Any]:
    """Compare two normalized field values according to SuperWiki comparison semantics."""
    if left is None and right is None:
        return {"status": "missing", "detail": "Both products leave this field blank."}
    if left is None or right is None:
        return {"status": "missing", "detail": "One product leaves this field blank."}
    if left.value_type != right.value_type:
        return {"status": "incomparable", "detail": "Incompatible field value types."}

    vtype = left.value_type
    if vtype == FieldValueType.NUMBER:
        if left.standard_unit != right.standard_unit:
            return {"status": "incomparable", "detail": "Incompatible standard units."}
        unit_converted = (left.display_unit != right.display_unit) and bool(left.standard_unit)
        same = left.value_num == right.value_num
        return {
            "status": "same" if same else "different",
            "unit_converted": unit_converted,
            "standard_unit": left.standard_unit,
            "left": left.value_num,
            "right": right.value_num,
        }

    if vtype in (FieldValueType.SINGLE_SELECT, FieldValueType.MULTI_SELECT):
        l_set = set(left.option_keys or [])
        r_set = set(right.option_keys or [])
        return {"status": "same" if l_set == r_set else "different", "left": sorted(l_set), "right": sorted(r_set)}

    if vtype == FieldValueType.BOOLEAN:
        return {"status": "same" if left.value_bool == right.value_bool else "different"}

    if vtype in (FieldValueType.TEXT, FieldValueType.LONG_TEXT, FieldValueType.URL):
        return {"status": "same" if left.value_text == right.value_text else "different"}

    return {"status": "incomparable", "detail": f"Comparison for {vtype.value} requires structured alignment."}
