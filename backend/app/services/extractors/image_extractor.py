"""Image extractor (PNG, JPG, JPEG, etc.) using Tesseract OCR with optional Gemini Vision fallback."""

import io
from typing import List

from PIL import Image

from app.models.schemas import ExtractedSegment
from app.services.extractors.base import ExtractionError
from app.services.extractors.ocr import extract_text_with_ocr

IMAGE_FORMAT_TO_MIME = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "WEBP": "image/webp",
    "GIF": "image/gif",
    "BMP": "image/bmp",
    "TIFF": "image/tiff",
}


def extract_image(
    file_bytes: bytes,
    filename: str = "image.png",
    enable_vision_fallback: bool = True,
) -> List[ExtractedSegment]:
    """Validate an image and extract text via Tesseract OCR with optional Gemini Vision fallback."""
    if not file_bytes:
        raise ExtractionError(f"Image file '{filename}' is empty.")

    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(file_bytes)) as img:
            fmt = (img.format or "PNG").upper()
    except Exception as exc:
        raise ExtractionError(f"Invalid or corrupted image file '{filename}': {exc}") from exc

    mime_type = IMAGE_FORMAT_TO_MIME.get(fmt, "image/png")
    extracted_text, method, warning = extract_text_with_ocr(
        image_bytes=file_bytes,
        mime_type=mime_type,
        enable_vision_fallback=enable_vision_fallback,
        context_label=f"image '{filename}'",
    )

    if not extracted_text:
        return [
            ExtractedSegment(
                source_filename=filename,
                source_type="image",
                page_number=1,
                section_label="Image Content",
                extraction_method="none",
                status="empty",
                warning=warning or f"No readable text could be extracted from '{filename}'.",
                text="",
            )
        ]

    return [
        ExtractedSegment(
            source_filename=filename,
            source_type="image",
            page_number=1,
            section_label="Image Content",
            extraction_method=method,
            status="extracted",
            warning=warning,
            text=extracted_text,
        )
    ]
