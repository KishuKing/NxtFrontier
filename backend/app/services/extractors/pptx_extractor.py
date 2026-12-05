"""PowerPoint (.pptx and .ppt) extractor preserving 1-based slide numbers and speaker notes."""

import io
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import List

from pptx import Presentation

from app.models.schemas import ExtractedSegment
from app.services.extractors.base import ExtractionError


def _extract_pptx_stream(
    file_bytes: bytes,
    filename: str,
    source_type: str = "pptx",
) -> List[ExtractedSegment]:
    """Extract slide titles, body text, tables, and speaker notes from PPTX bytes."""
    try:
        prs = Presentation(io.BytesIO(file_bytes))
    except Exception as exc:
        raise ExtractionError(f"Invalid or corrupted presentation '{filename}': {exc}") from exc

    if len(prs.slides) == 0:
        raise ExtractionError(f"Presentation '{filename}' contains 0 slides.")

    segments: List[ExtractedSegment] = []
    for idx, slide in enumerate(prs.slides, start=1):
        parts: List[str] = []
        slide_title: str | None = None

        if slide.shapes.title and slide.shapes.title.text:
            slide_title = slide.shapes.title.text.strip()

        for shape in slide.shapes:
            if shape.has_text_frame:
                text = "\n".join(
                    para.text.strip()
                    for para in shape.text_frame.paragraphs
                    if para.text and para.text.strip()
                )
                if text:
                    parts.append(text)
            elif shape.has_table:
                rows_text = []
                for row in shape.table.rows:
                    cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                    rows_text.append(" | ".join(cells))
                if rows_text:
                    parts.append("\n".join(rows_text))

        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                parts.append(f"[Speaker Notes]\n{notes}")

        combined = "\n\n".join(parts).strip()
        if combined:
            segments.append(
                ExtractedSegment(
                    source_filename=filename,
                    source_type=source_type,
                    slide_number=idx,
                    section_label=slide_title or f"Slide {idx}",
                    extraction_method="python_pptx",
                    status="extracted",
                    text=combined,
                )
            )
        else:
            segments.append(
                ExtractedSegment(
                    source_filename=filename,
                    source_type=source_type,
                    slide_number=idx,
                    section_label=slide_title or f"Slide {idx}",
                    extraction_method="none",
                    status="empty",
                    warning=f"Slide {idx} contains no extractable text.",
                    text="",
                )
            )

    return segments


def _convert_ppt_to_pptx(file_bytes: bytes, filename: str) -> bytes:
    """Convert legacy .ppt binary to .pptx using LibreOffice if available on PATH."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise ExtractionError(
            f"Legacy .ppt file '{filename}' requires LibreOffice (soffice) installed on the server "
            "for conversion, or please upload as .pptx/.pdf."
        )

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        ppt_path = tmp_path / "input.ppt"
        ppt_path.write_bytes(file_bytes)

        result = subprocess.run(
            [soffice, "--headless", "--convert-to", "pptx", "--outdir", str(tmp_path), str(ppt_path)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        pptx_path = tmp_path / "input.pptx"
        if result.returncode != 0 or not pptx_path.exists():
            raise ExtractionError(f"Failed to convert '{filename}' to .pptx: {result.stderr.strip()}")
        return pptx_path.read_bytes()


def extract_pptx(
    file_bytes: bytes,
    filename: str = "presentation.pptx",
    is_legacy_ppt: bool = False,
) -> List[ExtractedSegment]:
    """Extract text from .pptx or legacy .ppt files."""
    if not file_bytes:
        raise ExtractionError(f"Presentation file '{filename}' is empty.")

    if is_legacy_ppt:
        converted = _convert_ppt_to_pptx(file_bytes, filename)
        return _extract_pptx_stream(converted, filename=filename, source_type="ppt")

    return _extract_pptx_stream(file_bytes, filename=filename, source_type="pptx")
