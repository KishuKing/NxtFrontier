"""Pydantic schemas for document extraction, chunking, and Summary Book."""

from typing import List, Optional

from pydantic import BaseModel, Field


class ExtractedSegment(BaseModel):
    """A single extracted text unit with source page/slide provenance."""

    source_filename: str = Field(default="", description="Original uploaded filename")
    source_type: str = Field(..., description="File type: pdf, pptx, ppt, docx, txt, image")
    page_number: Optional[int] = Field(default=None, description="1-based page number if applicable")
    slide_number: Optional[int] = Field(default=None, description="1-based slide number if applicable")
    section_label: Optional[str] = Field(default=None, description="Heading, slide title, or section label")
    extraction_method: str = Field(
        default="direct",
        description="Method used: pymupdf, tesseract_ocr, gemini_vision, python_pptx, python_docx, txt_direct, none",
    )
    status: str = Field(default="extracted", description="extracted, empty, or failed")
    warning: Optional[str] = Field(default=None, description="Non-fatal warning or empty-page reason")
    text: str = Field(default="", description="Extracted plain/markdown text")


class ExtractionResult(BaseModel):
    """Full extraction output with explicit status and non-silent page/slide reporting."""

    source_filename: str
    source_type: str
    extraction_status: str = Field(..., description="completed, partial, or failed")
    segments: List[ExtractedSegment] = Field(default_factory=list)
    empty_pages: List[int] = Field(default_factory=list)
    empty_slides: List[int] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class DocumentChunkData(BaseModel):
    """A chunk ready for persistence in document_chunks."""

    chunk_index: int
    content: str
    page_number: Optional[int] = None
    slide_number: Optional[int] = None
    section_label: Optional[str] = None
    token_estimate: int = 0


# --- Structured Gemini Output Schemas ---


class SourceReferenceAI(BaseModel):
    """Reference linking a generated topic back to an uploaded document and page/slide."""

    document_id: str = Field(..., description="UUID or ID of the source document")
    document_name: str = Field(..., description="Original filename of the source document")
    page_numbers: List[int] = Field(default_factory=list, description="1-based page numbers referenced")
    slide_numbers: List[int] = Field(default_factory=list, description="1-based slide numbers referenced")
    relevance_note: Optional[str] = Field(default=None, description="Brief note on what this source contributed")


class TopicOutlineAI(BaseModel):
    """Canonical topic identified across uploaded documents."""

    topic_title: str = Field(..., description="Concise canonical topic title")
    short_description: str = Field(default="", description="1-2 sentence overview of the topic")
    difficulty: str = Field(default="medium", description="easy, medium, or hard")
    subtopics: List[str] = Field(default_factory=list, description="Subtopics within this topic")
    key_concepts: List[str] = Field(default_factory=list, description="Core concepts/definitions")
    sources: List[SourceReferenceAI] = Field(
        default_factory=list,
        description="Source documents and page/slide numbers used to build this topic",
    )


class TopicLearningContentAI(BaseModel):
    """Rich topic-by-topic learning page content saved in topic_summaries."""

    topic_overview: str = Field(..., description="Concise overview of what this topic covers")
    simple_explanation: str = Field(..., description="Clear, intuitive explanation for students")
    formal_definition: str = Field(default="", description="Precise academic/formal definition")
    types_and_classifications: List[str] = Field(
        default_factory=list,
        description="Types, categories, or classifications if applicable",
    )
    working_mechanism: str = Field(
        default="",
        description="How it works / underlying mechanism",
    )
    step_by_step_explanation: List[str] = Field(
        default_factory=list,
        description="Ordered step-by-step breakdown",
    )
    examples: List[str] = Field(default_factory=list, description="Concrete worked examples")
    real_world_applications: List[str] = Field(
        default_factory=list,
        description="Practical real-world applications",
    )
    advantages: List[str] = Field(default_factory=list, description="Key advantages/strengths")
    limitations: List[str] = Field(default_factory=list, description="Key limitations/trade-offs")
    important_points: List[str] = Field(
        default_factory=list,
        description="High-yield exam and revision points",
    )
    key_terminology: List[str] = Field(
        default_factory=list,
        description="Key terms and concise definitions",
    )
    diagram_description: Optional[str] = Field(
        default=None,
        description="Textual description of a relevant diagram ONLY if present in the source material",
    )
    general_ai_notes: Optional[str] = Field(
        default=None,
        description="Optional supplementary explanation beyond the uploaded notes, clearly separated",
    )


class ModuleAI(BaseModel):
    """A logical module grouping related topics within a subject."""

    module_title: str
    description: str = ""
    order_index: int = 1
    topics: List[TopicOutlineAI] = Field(default_factory=list)


class SubjectAI(BaseModel):
    """A top-level academic/domain subject identified across uploaded documents."""

    subject_title: str
    description: str = ""
    modules: List[ModuleAI] = Field(default_factory=list)


class LearningHierarchyAI(BaseModel):
    """Complete hierarchical Learning Space: Subject -> Module -> Topic."""

    subjects: List[SubjectAI] = Field(default_factory=list)


class TopicEdgeAI(BaseModel):
    """Directed relationship between two canonical topics."""

    source_topic_id: str = Field(..., description="Exact UUID of the source/prerequisite topic")
    target_topic_id: str = Field(..., description="Exact UUID of the target/dependent topic")
    relation_type: str = Field(
        default="relates_to",
        description="One of: prerequisite_of, relates_to, applied_in",
    )
    reason: str = Field(default="", description="Short 1-sentence explanation of how these topics connect")


class KnowledgeGraphAI(BaseModel):
    """Connected knowledge network edges across topics."""

    edges: List[TopicEdgeAI] = Field(default_factory=list)
