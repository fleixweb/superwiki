from __future__ import annotations

import io

import pdfplumber

from superwiki_core.infrastructure.parsers import ParsedFieldCandidate, ParsedProductCandidate


def parse_pdf_bytes(data: bytes, filename: str = "catalog.pdf") -> list[ParsedProductCandidate]:
    """Extract page-level text & table candidates using MIT-licensed pdfplumber."""
    candidates: list[ParsedProductCandidate] = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page_idx, page in enumerate(pdf.pages, start=1):
            text = (page.extract_text() or "").strip()
            tables = page.extract_tables() or []
            if not text and not tables:
                continue

            first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
            display_name = first_line[:120] if first_line else f"{filename} Page {page_idx}"

            fields: list[ParsedFieldCandidate] = []
            if text:
                fields.append(
                    ParsedFieldCandidate(
                        field_key="product_description",
                        value=text,
                        confidence=0.75,
                        source_locator={"type": "pdf_page", "page": page_idx},
                    )
                )
            if tables:
                fields.append(
                    ParsedFieldCandidate(
                        field_key="standard_specs",
                        value={"schema_version": 1, "tables": tables},
                        confidence=0.8,
                        source_locator={"type": "pdf_table", "page": page_idx, "table_count": len(tables)},
                    )
                )

            candidates.append(
                ParsedProductCandidate(
                    display_name=display_name,
                    fields=fields,
                    source_locator={"type": "pdf_page", "page": page_idx},
                    confidence=0.75,
                )
            )
    return candidates
