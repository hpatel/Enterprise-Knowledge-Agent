"""Node 3: RankEvidence — call EvidenceEngine."""

from app.agent.state import AgentState
from app.core.logging import get_logger
from app.retrieval.evidence import EvidenceEngine

logger = get_logger(__name__)


async def rank_node(state: AgentState) -> AgentState:
    """Rank evidence using the EvidenceEngine."""
    emit = state.get("_emit")
    if emit:
        await emit("ranking", "Ranking evidence...", {})

    evidence = state.get("evidence") or []
    question = state["question"]

    engine = EvidenceEngine()
    ranked = engine.score(evidence, question)

    logger.info("ranked_evidence", count=len(ranked))

    return {"ranked_evidence": ranked}
