"""Node 5: DetermineTruth — synthesize evidence, resolve conflicts, identify gaps."""

from app.agent.state import AgentState
from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.providers import ChatMessage, create_llm_provider
from app.schemas.query import TruthAssessment

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are a truth-determination specialist for an enterprise knowledge agent.
Given ranked evidence (with scores) and any detected conflicts, synthesize what is known,
assess confidence, and identify gaps.
Respond with JSON matching this schema:
{
  "summary": "...",
  "confidence_score": 0.0-1.0,
  "gaps": ["..."],
  "unresolved_questions": ["..."]
}
If evidence is insufficient, say so explicitly in the summary.
Never invent facts that are not supported by the evidence.
"""


def _format_evidence(evidence: list) -> str:
    """Format evidence for the LLM prompt."""
    parts = []
    for i, e in enumerate(evidence):
        parts.append(
            f"[{i}] (score={e.evidence_score:.2f}, authority={e.authority}, "
            f"title={e.document_title}) {e.content[:500]}"
        )
    return "\n\n".join(parts)


def _format_conflicts(conflicts: list) -> str:
    """Format conflicts for the LLM prompt."""
    if not conflicts:
        return "No conflicts detected."
    parts = []
    for c in conflicts:
        parts.append(
            f"[{c.conflict_type}] {c.description} (severity={c.severity}). "
            f"Resolution: {c.suggested_resolution}"
        )
    return "\n".join(parts)


async def determine_truth_node(state: AgentState) -> AgentState:
    """Synthesize evidence into a truth assessment."""
    emit = state.get("_emit")
    if emit:
        await emit("truth", "Synthesizing evidence...", {})

    settings: Settings = get_settings()
    llm = create_llm_provider(settings)

    evidence = state.get("ranked_evidence") or state.get("evidence") or []
    conflicts = state.get("conflicts") or []

    evidence_text = _format_evidence(evidence) if evidence else "(No evidence retrieved)"
    conflicts_text = _format_conflicts(conflicts)

    messages = [
        ChatMessage(role="system", content=SYSTEM_PROMPT),
        ChatMessage(
            role="user",
            content=(
                f"Question: {state['question']}\n\n"
                f"Evidence:\n{evidence_text}\n\n"
                f"Conflicts:\n{conflicts_text}"
            ),
        ),
    ]

    try:
        assessment = await llm.structured_output(
            messages,
            response_model=TruthAssessment,
        )
    except Exception as e:
        logger.warning("DetermineTruth LLM call failed: %s", e)
        assessment = TruthAssessment(
            summary="Evidence retrieved but could not be fully synthesized.",
            confidence_score=0.3,
            gaps=[],
            unresolved_questions=[state["question"]],
        )

    return {"truth_assessment": assessment}
