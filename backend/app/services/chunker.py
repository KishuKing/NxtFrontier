"""Text chunking preserving page/slide provenance."""

from typing import List

from app.models.schemas import DocumentChunkData, ExtractedSegment


def chunk_segments(
    segments: List[ExtractedSegment],
    max_chars: int = 1200,
    overlap_chars: int = 150,
) -> List[DocumentChunkData]:
    """Split ExtractedSegments into overlapping chunks without losing page/slide refs."""
    if max_chars <= overlap_chars:
        raise ValueError("max_chars must be greater than overlap_chars")

    chunks: List[DocumentChunkData] = []
    chunk_idx = 0

    for segment in segments:
        if segment.status != "extracted":
            continue
        text = segment.text.strip()
        if not text:
            continue

        start = 0
        text_len = len(text)
        while start < text_len:
            end = min(start + max_chars, text_len)
            if end < text_len:
                # Prefer breaking at a newline or space boundary when possible.
                split_at = max(text.rfind("\n", start, end), text.rfind(" ", start, end))
                if split_at > start + (max_chars // 2):
                    end = split_at

            chunk_text = text[start:end].strip()
            if chunk_text:
                chunks.append(
                    DocumentChunkData(
                        chunk_index=chunk_idx,
                        content=chunk_text,
                        page_number=segment.page_number,
                        slide_number=segment.slide_number,
                        section_label=segment.section_label,
                        token_estimate=max(1, len(chunk_text) // 4),
                    )
                )
                chunk_idx += 1

            if end >= text_len:
                break
            start = max(end - overlap_chars, start + 1)

    return chunks
