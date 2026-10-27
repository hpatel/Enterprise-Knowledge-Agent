"""LangGraph knowledge agent graph with bounded verification loop.

Graph structure:

  query_understanding → retrieve → rank → conflicts
                                                    ↘
                                           determine_truth → generate → verify
                                                                      ↓ (fail & iters < max)
                                                                      generate  (loop)
                                                                      ↓ (pass or max)
                                                                      __end__

The Generate→Verify loop is bounded by agent_max_verification_iterations.
"""

from collections.abc import Callable
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agent.nodes import (
    conflict_node,
    determine_truth_node,
    generate_answer_node,
    query_understanding_node,
    rank_node,
    retrieve_node,
    verify_answer_node,
)
from app.agent.state import AgentState
from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class KnowledgeAgent:
    """LangGraph-based knowledge agent."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.graph = build_agent_graph(self.settings)
        self.app = self.graph.compile()

    async def run(
        self,
        question: str,
        tenant_id: str,
        *,
        session: Any = None,
        doc_types: list[str] | None = None,
        departments: list[str] | None = None,
        authorities: list[str] | None = None,
        date_range: Any = None,
        emit: Callable[[str, str, dict], Any] | None = None,
    ) -> dict[str, Any]:
        """Run the agent and return the final state."""
        initial_state: AgentState = {
            "question": question,
            "tenant_id": tenant_id,
            "session": session,
            "doc_types": doc_types,
            "departments": departments,
            "authorities": authorities,
            "date_range": date_range,
            "evidence": [],
            "ranked_evidence": [],
            "conflicts": [],
            "unresolved_questions": [],
            "verification_feedback": [],
            "verification_iteration": 0,
            "verification_passed": False,
        }
        if emit:
            initial_state["_emit"] = emit

        result = await self.app.ainvoke(initial_state)

        # Extract final answer components
        draft = result.get("answer_draft")
        truth = result.get("truth_assessment")

        return {
            "answer": draft.answer if draft else "No answer generated.",
            "confidence": draft.confidence if draft else "low",
            "confidence_score": draft.confidence_score if draft else 0.0,
            "knowledge_date": result.get("knowledge_date"),
            "sources": self._build_sources(result),
            "conflicts": result.get("conflicts") or [],
            "evidence": result.get("ranked_evidence") or result.get("evidence") or [],
            "unresolved_questions": (
                result.get("unresolved_questions")
                or (truth.unresolved_questions if truth else [])
            ),
            "verification_iterations": result.get("verification_iteration", 0),
            "verification_feedback": result.get("verification_feedback") or [],
        }

    def _build_sources(self, result: dict[str, Any]) -> list[dict[str, Any]]:
        """Build source citations from the evidence and draft citations."""
        evidence = result.get("ranked_evidence") or result.get("evidence") or []
        draft = result.get("answer_draft")

        citations = draft.citations if draft else []

        sources = []
        for idx in citations:
            if 0 <= idx < len(evidence):
                e = evidence[idx]
                sources.append(
                    {
                        "index": idx,
                        "document_id": str(e.document_id),
                        "document_title": e.document_title,
                        "source_uri": e.source_uri,
                        "chunk_id": str(e.chunk_id),
                        "section_path": e.section_path,
                        "quote": e.content[:300],
                    }
                )
        return sources


def build_agent_graph(settings: Settings | None = None) -> StateGraph:
    """Build the agent state graph."""
    settings = settings or get_settings()

    graph = StateGraph(AgentState)

    # Add nodes
    graph.add_node("query_understanding", query_understanding_node)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("rank", rank_node)
    graph.add_node("conflicts", conflict_node)
    graph.add_node("determine_truth", determine_truth_node)
    graph.add_node("generate", generate_answer_node)
    graph.add_node("verify", verify_answer_node)

    # Main flow
    graph.add_edge(START, "query_understanding")
    graph.add_edge("query_understanding", "retrieve")
    graph.add_edge("retrieve", "rank")
    graph.add_edge("rank", "conflicts")
    graph.add_edge("conflicts", "determine_truth")
    graph.add_edge("determine_truth", "generate")
    graph.add_edge("generate", "verify")

    # Conditional: verification loop
    graph.add_conditional_edges(
        "verify",
        should_continue_verify,
        {
            "regenerate": "generate",
            "done": END,
        },
    )

    return graph


def should_continue_verify(state: AgentState) -> str:
    """Decide whether to regenerate or finish based on verification."""
    passed = state.get("verification_passed", False)
    iteration = state.get("verification_iteration", 0)

    if passed:
        logger.info("verification_passed", iteration=iteration)
        return "done"

    max_iterations = get_settings().agent_max_verification_iterations
    # Verify node is number 7; iterations are counted on the generate→verify cycle.
    # Increment happens inside verify; here we check the bound.
    if iteration >= max_iterations:
        logger.warning("verification_max_iterations_reached", iteration=iteration)
        return "done"

    logger.info("verification_failed_regenerating", iteration=iteration)
    return "regenerate"
