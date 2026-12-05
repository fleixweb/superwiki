from __future__ import annotations

import io
from pathlib import Path

import pytest
from openpyxl import Workbook

from superwiki_core.infrastructure.parsers.spreadsheet import parse_csv_bytes, parse_xlsx_bytes
from superwiki_core.infrastructure.parsers.web import UnsafeUrlError, validate_external_url
from superwiki_core.infrastructure.storage import LocalFileStorage


def test_csv_parser_extracts_candidates_and_cell_locators() -> None:
    csv_data = (
        "产品名,型号,材质,Brand\n"
        "工业离心泵,SW-3000X,304不锈钢,SuperPump\n"
        "高压隔膜泵,SW-5000Y,铝合金,SuperPump\n"
    ).encode()

    cands = parse_csv_bytes(csv_data, filename="pumps.csv")
    assert len(cands) == 2
    assert cands[0].display_name == "工业离心泵"
    assert cands[0].model_code == "SW-3000X"
    assert cands[0].source_locator == {"type": "spreadsheet_row", "sheet": "pumps.csv", "row": 2}

    mat_field = next(f for f in cands[0].fields if f.field_key == "material")
    assert mat_field.value == "304不锈钢"
    assert mat_field.source_locator["row"] == 2
    assert mat_field.source_locator["column"] == 3


def test_xlsx_parser_extracts_candidates() -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Products"
    ws.append(["Product Name", "Model", "SKU", "MOQ"])
    ws.append(["Solar Inverter 5kW", "INV-5000", "SKU-INV-5K", 10])
    buf = io.BytesIO()
    wb.save(buf)

    cands = parse_xlsx_bytes(buf.getvalue())
    assert len(cands) == 1
    assert cands[0].display_name == "Solar Inverter 5kW"
    assert cands[0].model_code == "INV-5000"
    assert cands[0].source_locator == {"type": "spreadsheet_row", "sheet": "Products", "row": 2}


def test_ssrf_url_validation_blocks_private_and_non_http() -> None:
    for bad_url in [
        "file:///etc/passwd",
        "ftp://example.com/catalog.pdf",
        "http://127.0.0.1:8000/api/v1/admin/fields",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal",
        "http://192.168.1.10/",
    ]:
        with pytest.raises(UnsafeUrlError):
            validate_external_url(bad_url)


def test_local_file_storage_lifecycle_and_traversal_guard(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    stored = storage.save_bytes("imports", "sample.csv", b"hello,world")
    assert storage.exists(stored.storage_key)
    assert storage.read_bytes(stored.storage_key) == b"hello,world"
    assert storage.delete(stored.storage_key) is True
    assert not storage.exists(stored.storage_key)

    with pytest.raises(ValueError):
        storage.read_bytes("../../etc/passwd")
