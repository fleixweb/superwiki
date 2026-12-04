from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any

from superwiki_core.domain.enums import FieldValueType
from superwiki_core.domain.fields import NormalizedFieldValue
from superwiki_core.domain.units import convert_to_standard


def _compare(actual: Any, op: str, target: Any) -> bool | None:
    if op in ("eq", "ne"):
        equal = (
            math.isclose(actual, target, rel_tol=1e-9, abs_tol=1e-9)
            if (isinstance(actual, (int, float)) and not isinstance(actual, bool))
            else actual == target
        )
        return equal if op == "eq" else not equal
    if op == "lte":
        return actual <= target
    if op == "gte":
        return actual >= target
    if op == "lt":
        return actual < target
    if op == "gt":
        return actual > target
    return None


def _match_value(
    fv: NormalizedFieldValue,
    op: str,
    target: Any,
    unit: str | None,
) -> tuple[bool | None, Any, Any]:
    kind = fv.value_type
    if kind in (FieldValueType.NUMBER, FieldValueType.RANGE):
        if isinstance(target, bool) or (unit and not fv.standard_unit):
            return None, None, None
        converted = convert_to_standard(float(target), unit or fv.standard_unit, fv.standard_unit)
        target = converted.standard_value
        if not math.isfinite(target):
            return None, None, None
        if kind == FieldValueType.NUMBER:
            if fv.value_num is None or not math.isfinite(fv.value_num):
                return None, None, None
            return _compare(fv.value_num, op, target), fv.value_num, target
        low, high = fv.value_num_min, fv.value_num_max
        if any(bound is not None and not math.isfinite(bound) for bound in (low, high)):
            return None, None, None
        actual = {
            "min": low,
            "max": high,
            "min_inclusive": fv.range_min_inclusive,
            "max_inclusive": fv.range_max_inclusive,
        }
        if op in ("eq", "contains"):
            if low is not None and (target < low or (target == low and not fv.range_min_inclusive)):
                return False, actual, target
            if high is not None and (
                target > high or (target == high and not fv.range_max_inclusive)
            ):
                return False, actual, target
            return (True if low is not None and high is not None else None), actual, target
        if op in ("gte", "gt"):
            if low is not None and (
                low > target or (low == target and (op == "gte" or not fv.range_min_inclusive))
            ):
                return True, actual, target
            if high is not None and (
                high < target or (high == target and (op == "gt" or not fv.range_max_inclusive))
            ):
                return False, actual, target
            return None, actual, target
        if op in ("lte", "lt"):
            if high is not None and (
                high < target or (high == target and (op == "lte" or not fv.range_max_inclusive))
            ):
                return True, actual, target
            if low is not None and (
                low > target or (low == target and (op == "lt" or not fv.range_min_inclusive))
            ):
                return False, actual, target
            return None, actual, target
    elif kind in (FieldValueType.TEXT, FieldValueType.LONG_TEXT):
        texts = [text for text in (fv.locale_values or {}).values() if text.strip()]
        if not texts and fv.value_text and fv.value_text.strip():
            texts = [fv.value_text]
        if not texts or not isinstance(target, str) or not target.strip():
            return None, None, None
        needle = target.strip().casefold()
        if op == "eq":
            return any(text.strip().casefold() == needle for text in texts), fv.value_text, target
        if op in ("contains", "includes"):
            return any(needle in text.casefold() for text in texts), fv.value_text, target
    elif kind in (FieldValueType.SINGLE_SELECT, FieldValueType.MULTI_SELECT):
        options = set(fv.option_keys or [])
        if not options or op not in ("eq", "contains", "includes", "in", "all"):
            return None, None, None
        raw_targets = target if isinstance(target, list) else [target]
        if not raw_targets or not all(isinstance(t, str) and t.strip() for t in raw_targets):
            return None, None, None
        targets = set(raw_targets)
        ok = targets <= options if op == "all" else bool(options & targets)
        return ok, sorted(options), target
    elif kind == FieldValueType.BOOLEAN and fv.value_bool is not None:
        if isinstance(target, bool):
            expected = target
        elif str(target).strip().casefold() in ("true", "1", "yes", "false", "0", "no"):
            expected = str(target).strip().casefold() in ("true", "1", "yes")
        else:
            return None, None, None
        if op in ("eq", "ne"):
            return _compare(fv.value_bool, op, expected), fv.value_bool, expected
    elif kind == FieldValueType.DATE and fv.value_date is not None:
        actual_date = fv.value_date.date()
        if isinstance(target, datetime):
            target_date = target.date()
        elif isinstance(target, date):
            target_date = target
        else:
            target_date = datetime.fromisoformat(str(target).strip()).date()
        return (
            _compare(actual_date, op, target_date),
            actual_date.isoformat(),
            target_date.isoformat(),
        )
    return None, None, None


def evaluate_conditions(
    values: dict[str, NormalizedFieldValue],
    conditions: list[dict[str, Any]],
    *,
    restricted_keys: set[str] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Only confirmed contradictions are unmatched; absence and invalid comparisons stay unknown."""
    result: dict[str, list[dict[str, Any]]] = {"matched": [], "unmatched": [], "unknown": []}
    for condition in conditions:
        key = str(condition.get("field_key") or "")
        if key in (restricted_keys or set()):
            result["unknown"].append(
                {"field_key": key, "reason": "Field is restricted from external access."}
            )
            continue
        fv = values.get(key)
        if fv is None:
            result["unknown"].append(
                {"field_key": key, "reason": "Field not filled on this product."}
            )
            continue
        op = condition.get("op", "eq")
        try:
            ok, actual, target = _match_value(fv, op, condition.get("value"), condition.get("unit"))
        except (TypeError, ValueError, OverflowError):
            ok = None
        if ok is None:
            result["unknown"].append(
                {"field_key": key, "reason": "Insufficient data or unsupported comparison."}
            )
        else:
            entry = {"field_key": key, "op": op, "actual": actual, "target": target}
            if fv.standard_unit:
                entry["unit"] = fv.standard_unit
            result["matched" if ok else "unmatched"].append(entry)
    return result
