from __future__ import annotations

import csv
import io
import re
from typing import Any

from openpyxl import load_workbook

from superwiki_core.infrastructure.parsers import ParsedFieldCandidate, ParsedProductCandidate

_NUMERIC_FIELD_DEFAULT_UNITS: dict[str, str | None] = {
    "weight": "kg",
    "net_weight": "kg",
    "gross_weight": "kg",
    "moq": None,
}
_NUM_WITH_UNIT_RE = re.compile(r"^\s*([-+]?\d+(?:\.\d+)?)\s*([A-Za-z%°℃µμ/]+)?\s*$")
_HEADER_UNIT_RE = re.compile(r"[（(]\s*([A-Za-z%°℃µμ/]+)\s*[)）]")


def _parse_numeric_cell(
    raw_val: Any,
    header: str,
    default_unit: str | None,
) -> tuple[float | int | str, str | None]:
    header_unit_match = _HEADER_UNIT_RE.search(header)
    header_unit = header_unit_match.group(1) if header_unit_match else None

    if isinstance(raw_val, (int, float)) and not isinstance(raw_val, bool):
        return raw_val, header_unit or default_unit

    text = str(raw_val).strip().replace(",", "")
    m = _NUM_WITH_UNIT_RE.match(text)
    if m:
        num = float(m.group(1))
        val: float | int = int(num) if num.is_integer() and "." not in m.group(1) else num
        unit = m.group(2) or header_unit or default_unit
        return val, unit
    return str(raw_val).strip(), header_unit or default_unit

# Common CN/EN foreign-trade spreadsheet header aliases -> SuperWiki built-in field_keys
HEADER_TO_FIELD_KEY: dict[str, str] = {
    "产品名": "product_name",
    "产品名称": "product_name",
    "product name": "product_name",
    "name": "product_name",
    "型号": "model_code",
    "model": "model_code",
    "model number": "model_code",
    "model_code": "model_code",
    "sku": "sku",
    "品牌": "brand",
    "brand": "brand",
    "品类": "category",
    "category": "category",
    "材质": "material",
    "material": "material",
    "颜色": "color",
    "color": "color",
    "尺寸": "dimensions",
    "dimensions": "dimensions",
    "重量": "weight",
    "weight": "weight",
    "净重": "net_weight",
    "net weight": "net_weight",
    "毛重": "gross_weight",
    "gross weight": "gross_weight",
    "moq": "moq",
    "hs编码": "hs_code",
    "hs 编码": "hs_code",
    "hs code": "hs_code",
    "卖点": "selling_points",
    "selling points": "selling_points",
    "产品描述": "product_description",
    "description": "product_description",
}


def _rows_to_candidates(
    sheet_name: str,
    rows: list[list[Any]],
) -> list[ParsedProductCandidate]:
    if len(rows) < 2:
        return []

    raw_headers = [str(c).strip() if c is not None else "" for c in rows[0]]
    mapped_cols: list[tuple[int, str, str]] = []
    for idx, header in enumerate(raw_headers):
        if not header:
            continue
        norm = header.lower().strip()
        base_norm = _HEADER_UNIT_RE.sub("", norm).strip()
        field_key = HEADER_TO_FIELD_KEY.get(norm) or HEADER_TO_FIELD_KEY.get(base_norm)
        if field_key:
            mapped_cols.append((idx, header, field_key))

    candidates: list[ParsedProductCandidate] = []
    for row_offset, row in enumerate(rows[1:], start=2):
        if not any(cell is not None and str(cell).strip() for cell in row):
            continue

        fields: list[ParsedFieldCandidate] = []
        display_name = ""
        model_code: str | None = None

        for col_idx, header, field_key in mapped_cols:
            if col_idx >= len(row):
                continue
            val = row[col_idx]
            if val is None or str(val).strip() == "":
                continue
            val_str = str(val).strip()
            if field_key == "product_name":
                display_name = val_str
            elif field_key == "model_code":
                model_code = val_str

            parsed_val: Any = val_str
            parsed_unit: str | None = None
            if field_key in _NUMERIC_FIELD_DEFAULT_UNITS:
                parsed_val, parsed_unit = _parse_numeric_cell(
                    val,
                    header,
                    _NUMERIC_FIELD_DEFAULT_UNITS[field_key],
                )

            fields.append(
                ParsedFieldCandidate(
                    field_key=field_key,
                    value=parsed_val,
                    unit=parsed_unit,
                    confidence=0.9,
                    source_locator={
                        "type": "spreadsheet_cell",
                        "sheet": sheet_name,
                        "row": row_offset,
                        "column": col_idx + 1,
                        "header": header,
                    },
                )
            )

        if not display_name:
            display_name = model_code or f"{sheet_name} Row {row_offset}"

        candidates.append(
            ParsedProductCandidate(
                display_name=display_name,
                model_code=model_code,
                fields=fields,
                source_locator={"type": "spreadsheet_row", "sheet": sheet_name, "row": row_offset},
                confidence=0.9,
            )
        )
    return candidates


def parse_csv_bytes(data: bytes, filename: str = "upload.csv") -> list[ParsedProductCandidate]:
    text = data.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = [list(r) for r in reader]
    return _rows_to_candidates(filename, rows)


def parse_xlsx_bytes(data: bytes) -> list[ParsedProductCandidate]:
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    all_candidates: list[ParsedProductCandidate] = []
    try:
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            all_candidates.extend(_rows_to_candidates(sheet_name, rows))
    finally:
        wb.close()
    return all_candidates
