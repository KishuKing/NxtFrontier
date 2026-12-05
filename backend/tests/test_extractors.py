"""Unit tests for multi-format document extractors, OCR fallback, and chunker."""

import io
from unittest.mock import patch

import pymupdf
import pytest
from docx import Document
from PIL import Image, ImageDraw
from pptx import Presentation

from app.services.chunker import chunk_segments
from app.services.extractors.base import ExtractionError
from app.services.extractors.dispatcher import extract_document


def _make_pdf_bytes(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_image_bytes(fmt: str = "PNG") -> bytes:
    img = Image.new("RGB", (320, 120), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((20, 40), "Adaptive Learning Notes", fill="black")
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _make_pptx_bytes(slides: list[tuple[str, str]]) -> bytes:
    prs = Presentation()
    layout = prs.slide_layouts[1]
    for title, body in slides:
        slide = prs.slides.add_slide(layout)
        if title:
            slide.shapes.title.text = title
        if body:
            slide.placeholders[1].text = body
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _make_docx_bytes() -> bytes:
    doc = Document()
    doc.add_heading("Operating Systems", level=1)
    doc.add_paragraph("Processes and threads are fundamental execution units.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Concept"
    table.cell(0, 1).text = "Description"
    table.cell(1, 0).text = "Paging"
    table.cell(1, 1).text = "Avoids external fragmentation"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_pdf_extraction_preserves_pages_and_filename() -> None:
    pdf_bytes = _make_pdf_bytes(
        [
            "Page one introduces Neural Networks and perceptrons.",
            "Page two covers Backpropagation and gradient descent.",
        ]
    )
    result = extract_document("notes.pdf", pdf_bytes, enable_ocr=False)
    assert result.extraction_status == "completed"
    assert result.source_filename == "notes.pdf"
    assert len(result.segments) == 2
    assert result.segments[0].page_number == 1
    assert result.segments[0].extraction_method == "pymupdf"
    assert result.segments[1].page_number == 2


def test_pdf_does_not_silently_skip_empty_pages() -> None:
    pdf_bytes = _make_pdf_bytes(
        [
            "Page one has plenty of readable educational content here.",
            "",  # Blank page
        ]
    )
    result = extract_document("with_blank.pdf", pdf_bytes, enable_ocr=False)
    assert result.extraction_status == "partial"
    assert result.empty_pages == [2]
    assert len(result.segments) == 2
    assert result.segments[1].status == "empty"
    assert len(result.warnings) >= 1


def test_scanned_pdf_uses_tesseract_then_vision_fallback() -> None:
    # Page 1 has no digital text -> triggers OCR
    pdf_bytes = _make_pdf_bytes([""])

    with patch(
        "app.services.extractors.ocr.run_tesseract_ocr",
        return_value=("Scanned page text extracted by Tesseract OCR.", None),
    ):
        result = extract_document("scanned.pdf", pdf_bytes, enable_ocr=True, enable_vision_fallback=True)
        assert result.extraction_status == "completed"
        assert result.segments[0].extraction_method == "tesseract_ocr"
        assert "Tesseract OCR" in result.segments[0].text

    # Now simulate handwritten PDF where Tesseract fails -> Gemini Vision fallback
    with (
        patch("app.services.extractors.ocr.run_tesseract_ocr", return_value=("", "Tesseract not found")),
        patch("app.services.extractors.ocr.extract_text_from_image_bytes", return_value="Handwritten notes on Bayes Theorem."),
    ):
        result_vis = extract_document("handwritten.pdf", pdf_bytes, enable_ocr=True, enable_vision_fallback=True)
        assert result_vis.extraction_status == "completed"
        assert result_vis.segments[0].extraction_method == "gemini_vision"
        assert "Bayes Theorem" in result_vis.segments[0].text


@pytest.mark.parametrize("ext,fmt", [(".png", "PNG"), (".jpg", "JPEG"), (".jpeg", "JPEG")])
def test_image_extraction_png_jpg_jpeg(ext: str, fmt: str) -> None:
    img_bytes = _make_image_bytes(fmt)
    with patch(
        "app.services.extractors.ocr.run_tesseract_ocr",
        return_value=("Adaptive Learning Notes from OCR", None),
    ):
        result = extract_document(f"diagram{ext}", img_bytes)
        assert result.extraction_status == "completed"
        assert result.source_filename == f"diagram{ext}"
        assert result.segments[0].extraction_method == "tesseract_ocr"


def test_pptx_extraction_preserves_slides_and_reports_empty() -> None:
    pptx_bytes = _make_pptx_bytes(
        [
            ("Intro to DBMS", "Relational algebra and SQL basics."),
            ("", ""),  # Empty slide
        ]
    )
    result = extract_document("lecture.pptx", pptx_bytes)
    assert result.extraction_status == "partial"
    assert result.empty_slides == [2]
    assert result.segments[0].slide_number == 1
    assert result.segments[0].source_filename == "lecture.pptx"
    assert result.segments[1].status == "empty"


def test_docx_extraction_paragraphs_and_tables() -> None:
    docx_bytes = _make_docx_bytes()
    result = extract_document("os_notes.docx", docx_bytes)
    assert result.extraction_status == "completed"
    assert "Operating Systems" in result.segments[0].section_label
    assert "Paging | Avoids external fragmentation" in result.segments[0].text


def test_txt_extraction_and_chunking() -> None:
    text = ("Adaptive learning systems personalize study paths. " * 40).encode("utf-8")
    result = extract_document("readme.txt", text)
    assert result.extraction_status == "completed"
    assert result.segments[0].extraction_method == "txt_direct"
    chunks = chunk_segments(result.segments, max_chars=300, overlap_chars=50)
    assert len(chunks) > 1
    assert all(c.page_number == 1 for c in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_unsupported_extension_raises() -> None:
    with pytest.raises(ExtractionError):
        extract_document("archive.zip", b"1234")
