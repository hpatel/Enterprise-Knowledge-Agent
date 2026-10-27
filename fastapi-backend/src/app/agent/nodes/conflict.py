"""Node 4: DetectConflicts — call ConflictEngine."""

from app.agent.state import AgentState
from app.core.logging import get_logger
from app.retrieval.conflict import ConflictEngine

logger = get_logger(__name__)


async def conflict_node(state: AgentState) -> AgentState:
    """Detect conflicts across the ranked evidence."""
    emit = state.get("_emit")
    if emit:
        await emit("conflicts", "Checking for conflicting sources...", {})

    session = state.get("session")
    if session is None:
        raise ValueError("session is required in agent state for conflict_node")

    evidence = state.get("ranked_evidence") or state.get("evidence") or []
    tenant_id = state["tenant_id"]

    engine = ConflictEngine()
    conflicts = await engine.detect(tenant_id, evidence, session)

    logger.info("detected_conflicts", count=len(conflicts))

    return {"conflicts": conflicts}
