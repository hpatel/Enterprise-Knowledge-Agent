"""Query/agent schemas: request, answer, verification."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.retrieval import ConflictItem, DateRangeFilter, EvidenceItem

# --- Query request ---


class QueryRequest(BaseModel):
    """Schema for an agent query."""

    question: str = Field(..., min_length=1, max_length=2000)
    doc_types: list[str] | None = None
    departments: list[str] | None = None
    authorities: list[str] | None = None
    date_range: DateRangeFilter | None = None
    top_k: int = Field(10, ge=1, le=50)


# --- Sources ---


class AnswerSource(BaseModel):
    """A citation source in the answer."""

    index: int
    document_id: UUID
    document_title: str
    source_uri: str
    chunk_id: UUID | None = None
    section_path: str | None = None
    quote: str | None = None


# --- Answer response ---


class AnswerResponse(BaseModel):
    """Final structured answer from the agent."""

    answer: str
    confidence: str  # high / medium / low
    confidence_score: float = Field(0.0, ge=0.0, le=1.0)
    knowledge_date: datetime
    sources: list[AnswerSource]
    conflicts: list[ConflictItem]
    evidence: list[EvidenceItem]
    unresolved_questions: list[str] = Field(default_factory=list)
    verification_iterations: int = 0
    verification_feedback: list[str] = Field(default_factory=list)


# --- Verification ---


class VerificationResult(BaseModel):
    """Result of the VerifyAnswer node."""

    passed: bool
    issues: list[str] = Field(default_factory=list)
    feedback: str = ""


# --- LLM structured outputs ---


class QueryUnderstanding(BaseModel):
    """Output of the QueryUnderstanding node."""

    decomposed_questions: list[str]
    search_terms: list[str]
    intent: str
    entities: list[str] = Field(default_factory=list)


class TruthAssessment(BaseModel):
    """Output of the DetermineTruth node."""

    summary: str
    confidence_score: float = Field(0.0, ge=0.0, le=1.0)
    gaps: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)


class DraftAnswer(BaseModel):
    """Output of the GenerateAnswer node."""

    answer: str
    citations: list[int]  # indices into the evidence list
    confidence: str  # high / medium / low
    confidence_score: float = Field(0.0, ge=0.0, le=1.0)


# --- Agent events (SSE) ---


class QueryEvent(BaseModel):
    """Progressive event emitted during query execution."""

    event: str  # retrieving / ranking / conflicts / generating / verifying / complete / error
    message: str = ""
    data: dict[str, Any] = Field(default_factory=dict)
