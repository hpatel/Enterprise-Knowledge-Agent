"""Node 1: QueryUnderstanding — decompose, expand, identify intent/entities."""

from app.agent.state import AgentState
from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.providers import ChatMessage, create_llm_provider
from app.schemas.query import QueryUnderstanding

logger = get_logger(__name__)

SYSTEM_PROMPT = (
    "You are a query understanding specialist for an enterprise knowledge agent. "
    "Given a user question, decompose it into sub-questions, extract search "
    "terms, and identify the intent. "
    "Respond with JSON matching this schema: "
    '{"decomposed_questions": ["..."], "search_terms": ["..."], '
    '"intent": "factual|procedural|comparative|other", "entities": ["..."]} '
    "Keep the primary search terms close to the original question wording."
)


async def query_understanding_node(state: AgentState) -> AgentState:
    """Decompose the user question and extract search terms."""
    emit = state.get("_emit")
    if emit:
        await emit("understanding", "Understanding the question...", {})

    settings: Settings = get_settings()
    llm = create_llm_provider(settings)

    messages = [
        ChatMessage(role="system", content=SYSTEM_PROMPT),
        ChatMessage(role="user", content=f"Question: {state['question']}"),
    ]

    try:
        understanding = await llm.structured_output(
            messages,
            response_model=QueryUnderstanding,
        )
    except Exception as e:
        logger.warning("Query understanding LLM call failed: %s", e)
        # Fallback: simple decomposition
        understanding = QueryUnderstanding(
            decomposed_questions=[state["question"]],
            search_terms=[state["question"]],
            intent="factual",
            entities=[],
        )

    # Use the original question as the primary search term if not present
    search_terms = understanding.search_terms
    if state["question"] not in search_terms:
        search_terms.insert(0, state["question"])

    logger.info("query_understood", intent=understanding.intent)

    return {
        "query_understanding": understanding,
        "query_terms": search_terms,
    }
