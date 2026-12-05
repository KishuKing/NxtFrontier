"""Plain text (.txt) extractor with encoding detection."""

from typing import List

import chardet

from app.models.schemas import ExtractedSegment
from app.services.extractors.base import ExtractionError


def extract_txt(file_bytes: bytes, filename: str = "notes.txt") -> List[ExtractedSegment]:
    """Decode plain text bytes and return an ExtractedSegment."""
    if not file_bytes:
        raise ExtractionError(f"TXT file '{filename}' is empty.")

    try:
        text = file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        detected = chardet.detect(file_bytes)
        encoding = detected.get("encoding") or "latin-1"
        text = file_bytes.decode(encoding, errors="replace")

    cleaned = text.strip()
    if not cleaned:
        return [
            ExtractedSegment(
                source_filename=filename,
                source_type="txt",
                page_number=1,
                section_label="Document Text",
                extraction_method="none",
                status="empty",
                warning=f"TXT file '{filename}' contains only whitespace.",
                text="",
            )
        ]

    return [
        ExtractedSegment(
            source_filename=filename,
            source_type="txt",
            page_number=1,
            section_label="Document Text",
            extraction_method="txt_direct",
            status="extracted",
            text=cleaned,
        )
    ]
