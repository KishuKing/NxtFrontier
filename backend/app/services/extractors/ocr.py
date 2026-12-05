"""OCR utilities: Tesseract OCR primary with optional Gemini Vision fallback for handwritten notes."""

import io
import os
import shutil
from typing import Optional, Tuple

import pytesseract
from PIL import Image

from app.core.config import get_settings
from app.core.gemini_client import GeminiConfigError, extract_text_from_image_bytes

MIN_OCR_TEXT_CHARS = 15

COMMON_WINDOWS_TESSERACT_PATHS = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)


def configure_tesseract() -> Optional[str]:
    """Locate and configure the Tesseract executable path if available."""
    settings = get_settings()
    if settings.tesseract_cmd and os.path.exists(settings.tesseract_cmd):
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
        return settings.tesseract_cmd

    on_path = shutil.which("tesseract")
    if on_path:
        pytesseract.pytesseract.tesseract_cmd = on_path
        return on_path

    for candidate in COMMON_WINDOWS_TESSERACT_PATHS:
        if os.path.exists(candidate):
            pytesseract.pytesseract.tesseract_cmd = candidate
            return candidate

    return None


def run_tesseract_ocr(image_bytes: bytes) -> Tuple[str, Optional[str]]:
    """Run Tesseract OCR on image bytes. Returns (text, error_message)."""
    configure_tesseract()
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            text = (pytesseract.image_to_string(img) or "").strip()
            return text, None
    except pytesseract.TesseractNotFoundError:
        return "", "Tesseract OCR binary is not installed or not on PATH."
    except Exception as exc:
        return "", f"Tesseract OCR failed: {exc}"


def extract_text_with_ocr(
    image_bytes: bytes,
    mime_type: str = "image/png",
    enable_vision_fallback: bool = True,
    context_label: str = "image",
) -> Tuple[str, str, Optional[str]]:
    """Extract text via Tesseract OCR first, with optional Gemini Vision fallback.

    Returns (text, extraction_method, warning_message).
    """
    tess_text, tess_err = run_tesseract_ocr(image_bytes)
    if len(tess_text) >= MIN_OCR_TEXT_CHARS:
        return tess_text, "tesseract_ocr", None

    warnings = []
    if tess_err:
        warnings.append(tess_err)
    elif not tess_text:
        warnings.append(f"Tesseract OCR found no text in {context_label}.")
    else:
        warnings.append(f"Tesseract OCR yielded minimal text ({len(tess_text)} chars) in {context_label}.")

    if enable_vision_fallback:
        try:
            vision_text = extract_text_from_image_bytes(
                image_bytes=image_bytes,
                mime_type=mime_type,
                prompt=(
                    f"Extract all printed or handwritten text, headings, formulas, tables, "
                    f"and diagram labels from this {context_label}. Preserve structure in Markdown."
                ),
            )
            if vision_text:
                return vision_text, "gemini_vision", "; ".join(warnings) if warnings else None
            warnings.append(f"Gemini Vision fallback found no readable text in {context_label}.")
        except GeminiConfigError as exc:
            warnings.append(f"Gemini Vision fallback unavailable: {exc}")
        except Exception as exc:
            warnings.append(f"Gemini Vision fallback failed: {exc}")

    # Return whatever minimal text Tesseract got, or empty string with full warning
    if tess_text:
        return tess_text, "tesseract_ocr", "; ".join(warnings)
    return "", "none", "; ".join(warnings)
