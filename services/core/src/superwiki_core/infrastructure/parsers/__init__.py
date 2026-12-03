"""Compliant document, spreadsheet, web, and Vision OCR parser adapters (zero GPL/AGPL)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ParsedFieldCandidate:
    field_key: str
    value: Any
    unit: str | None = None
    confidence: float = 0.85
    source_locator: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedProductCandidate:
    display_name: str
    model_code: str | None = None
    fields: list[ParsedFieldCandidate] = field(default_factory=list)
    source_locator: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.85


class OcrProvider(Protocol):
    """Abstract OCR/Vision provider (implemented by VisionLlmOcrProvider or future plugins)."""

    async def extract_from_image(self, image_bytes: bytes, mime_type: str) -> list[ParsedProductCandidate]:
        ...
