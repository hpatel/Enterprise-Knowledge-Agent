"""Agent state definition for the LangGraph knowledge agent."""

from datetime import datetime
from typing import Any, TypedDict

from app.schemas.query import DraftAnswer, QueryUnderstanding, TruthAssessment
from app.schemas.retrieval import ConflictItem, EvidenceItem

# Use a plain TypedDict for the agent state.
# All fields are optional because nodes set them incrementally.


class AgentState(TypedDict, total=False):
    """State shared across agent nodes.

    Nodes add their outputs incrementally. LangGraph merges dict returns
    at each node boundary.
    """

    # Input
    question: str
    tenant_id: str
    doc_types: list[str] | None
    departments: list[str] | None
    authorities: list[str] | None
    date_range: Any  # DateRangeFilter | None
    session: Any  # AsyncSession for DB access in nodes

    # Node 1: QueryUnderstanding
    query_understanding: QueryUnderstanding

    # Nodes 2-4: Retrieve / Rank / Conflicts
    evidence: list[EvidenceItem]
    ranked_evidence: list[EvidenceItem]
    conflicts: list[ConflictItem]
    knowledge_date: datetime
    query_terms: list[str]

    # Node 5: DetermineTruth
    truth_assessment: TruthAssessment

    # Node 6: GenerateAnswer (looped with Node 7)
    answer_draft: DraftAnswer

    # Node 7: VerifyAnswer
    verification: dict[str, Any]
    verification_passed: bool
    verification_feedback: list[str]
    verification_iteration: int

    # Final
    final_answer: str
    confidence: str
    confidence_score: float
    sources: list[Any]
    unresolved_questions: list[str]

    # Event callback (optional, for SSE streaming)
    _emit: Any
