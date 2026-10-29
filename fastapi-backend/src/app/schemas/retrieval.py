"""Retrieval, evidence, and conflict schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

# --- Retrieval request ---


class DateRangeFilter(BaseModel):
    """Date range filter for retrieval."""

    start: datetime | None = None
    end: datetime | None = None


class RetrieveRequest(BaseModel):
    """Schema for a retrieval query."""

    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(10, ge=1, le=50)
    score_threshold: float = Field(0.0, ge=0.0, le=1.0)
    doc_types: list[str] | None = None
    departments: list[str] | None = None
    authorities: list[str] | None = None
    date_range: DateRangeFilter | None = None
    include_conflicts: bool = True


# --- Evidence ---


class EvidenceItem(BaseModel):
    """A single piece of ranked evidence."""

    chunk_id: UUID
    document_id: UUID
    document_title: str
    source_uri: str
    source_type: str
    doc_type: str
    department: str | None = None
    authority: str
    version: str | None = None
    effective_date: datetime | None = None
    expiration_date: datetime | None = None
    modified_date: datetime | None = None
    section_path: str | None = None
    content: str
    vector_score: float = 0.0

    # Evidence engine scores (0-1 each)
    authority_score: float = 0.0
    freshness_score: float = 0.0
    relevance_score: float = 0.0
    specificity_score: float = 0.0
    corroboration_score: float = 0.0
    version_validity_score: float = 1.0

    # Final composite score (0-1)
    evidence_score: float = 0.0

    # Version validity details
    is_superseded: bool = False
    is_expired: bool = False
    superseded_by: str | None = None

    # Prompt-injection scan (Phase 6.4): True = chunk text contains signals
    # that look like instructions aimed at an LLM. Non-blocking: the chunk is
    # still returned, but the agent must treat it as untrusted data.
    injection_risk: bool = False


# --- Conflicts ---


class ConflictItem(BaseModel):
    """A detected conflict between evidence sources."""

    conflict_type: str  # superseded_version / effective_date / policy_vs_unofficial
    severity: str  # high / medium / low
    description: str
    involved_document_ids: list[UUID]
    involved_titles: list[str]
    suggested_resolution: str


# --- Retrieval response ---


class RetrievalResponse(BaseModel):
    """Response from the retrieval endpoint."""

    query: str
    evidence: list[EvidenceItem]
    conflicts: list[ConflictItem]
    knowledge_date: datetime
    total_evidence: int
    truncated: bool
