"""Node 2: RetrieveEvidence — call RetrievalService."""

from app.agent.state import AgentState
from app.core.logging import get_logger
from app.retrieval.service import RetrievalService
from app.schemas.retrieval import RetrieveRequest

logger = get_logger(__name__)


async def retrieve_node(state: AgentState) -> AgentState:
    """Retrieve evidence for the query from the vector store."""
    emit = state.get("_emit")
    if emit:
        await emit("retrieving", "Searching the knowledge base...", {})

    session = state.get("session")
    if session is None:
        raise ValueError("session is required in agent state for retrieve_node")

    question = state["question"]
    tenant_id = state["tenant_id"]

    # Build a RetrieveRequest using the best search terms
    search_text = " ".join(state.get("query_terms") or [question])

    request = RetrieveRequest(
        query=search_text,
        top_k=10,
        score_threshold=0.0,
        doc_types=state.get("doc_types"),
        departments=state.get("departments"),
        authorities=state.get("authorities"),
        date_range=state.get("date_range"),
        include_conflicts=True,
    )

    service = RetrievalService()
    evidence = await service.search(tenant_id, request, session)
    knowledge_date = await service.get_knowledge_date(tenant_id, session)

    logger.info("retrieved_evidence", count=len(evidence))

    return {
        "evidence": evidence,
        "knowledge_date": knowledge_date,
    }
