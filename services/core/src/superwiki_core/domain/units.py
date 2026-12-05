from __future__ import annotations

from dataclasses import dataclass

import pint

_UREG = pint.UnitRegistry()

# Normalize common foreign-trade unit shorthands to Pint canonical names.
UNIT_ALIASES: dict[str, str] = {
    "mm": "millimeter",
    "cm": "centimeter",
    "m": "meter",
    "in": "inch",
    "inch": "inch",
    "g": "gram",
    "kg": "kilogram",
    "t": "metric_ton",
    "lb": "pound",
    "w": "watt",
    "W": "watt",
    "kw": "kilowatt",
    "kW": "kilowatt",
    "v": "volt",
    "V": "volt",
    "kv": "kilovolt",
    "kV": "kilovolt",
    "a": "ampere",
    "A": "ampere",
    "hz": "hertz",
    "Hz": "hertz",
    "l": "liter",
    "L": "liter",
    "ml": "milliliter",
    "mL": "milliliter",
    "m3": "meter ** 3",
    "cbm": "meter ** 3",
    "bar": "bar",
    "mpa": "megapascal",
    "MPa": "megapascal",
    "psi": "psi",
    "C": "degC",
    "degC": "degC",
    "F": "degF",
    "degF": "degF",
}


class UnitConversionError(ValueError):
    """Raised when a unit is missing, unknown, or dimensionally incompatible."""


@dataclass(frozen=True)
class ConversionResult:
    standard_value: float
    standard_unit: str
    display_value: float
    display_unit: str
    converted: bool


def _resolve_unit(unit: str) -> str:
    cleaned = unit.strip()
    if not cleaned:
        raise UnitConversionError("Unit must not be empty.")
    return UNIT_ALIASES.get(cleaned, cleaned)


def convert_to_standard(
    value: float,
    from_unit: str | None,
    standard_unit: str | None,
) -> ConversionResult:
    if not standard_unit:
        if from_unit:
            return ConversionResult(
                standard_value=float(value),
                standard_unit=from_unit.strip(),
                display_value=float(value),
                display_unit=from_unit.strip(),
                converted=False,
            )
        return ConversionResult(
            standard_value=float(value),
            standard_unit="",
            display_value=float(value),
            display_unit="",
            converted=False,
        )

    if not from_unit:
        raise UnitConversionError(
            f"Missing unit for numeric value; standard unit '{standard_unit}' is required."
        )

    src_name = _resolve_unit(from_unit)
    dst_name = _resolve_unit(standard_unit)

    try:
        qty = _UREG.Quantity(float(value), src_name)
        converted_qty = qty.to(dst_name)
    except (pint.UndefinedUnitError, pint.DimensionalityError, ValueError) as exc:
        raise UnitConversionError(
            f"Cannot convert unit '{from_unit}' to standard unit '{standard_unit}': {exc}"
        ) from exc

    return ConversionResult(
        standard_value=float(converted_qty.magnitude),
        standard_unit=standard_unit,
        display_value=float(value),
        display_unit=from_unit,
        converted=(src_name != dst_name),
    )
