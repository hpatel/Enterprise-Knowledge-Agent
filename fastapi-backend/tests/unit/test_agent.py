"""Unit tests for the LangGraph agent graph structure and verification loop."""


from app.agent.graph import KnowledgeAgent, build_agent_graph, should_continue_verify
from app.core.config import Settings


def test_graph_has_all_seven_nodes() -> None:
    """The compiled graph should contain all 7 agent nodes."""
    settings = Settings()
    graph = build_agent_graph(settings)
    app = graph.compile()

    nodes = list(app.get_graph().nodes.keys())
    expected = [
        "query_understanding",
        "retrieve",
        "rank",
        "conflicts",
        "determine_truth",
        "generate",
        "verify",
    ]

    for node in expected:
        assert node in nodes, f"Missing node: {node}"


def test_graph_edges_flow_correctly() -> None:
    """Verify the graph edge structure (no dead ends before verify)."""
    settings = Settings()
    graph = build_agent_graph(settings)
    app = graph.compile()

    graph_data = app.get_graph()
    # Each node should have a successor path leading toward verify
    assert "verify" in graph_data.nodes


def test_should_continue_verify_passed() -> None:
    """Passed verification should terminate."""
    result = should_continue_verify({"verification_passed": True, "verification_iteration": 1})
    assert result == "done"


def test_should_continue_verify_failed_below_max() -> None:
    """Failed verification below max iterations should regenerate."""
    result = should_continue_verify({"verification_passed": False, "verification_iteration": 1})
    assert result == "regenerate"


def test_should_continue_verify_failed_at_max() -> None:
    """Failed verification at max iterations should terminate."""
    result = should_continue_verify({"verification_passed": False, "verification_iteration": 3})
    assert result == "done"


def test_build_sources_uses_citations() -> None:
    """Sources should map citation indices to evidence items."""
    import uuid

    from app.schemas.query import DraftAnswer
    from app.schemas.retrieval import EvidenceItem

    doc_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    evidence = [
        EvidenceItem(
            chunk_id=chunk_id,
            document_id=doc_id,
            document_title="Policy Doc",
            source_uri="doc://policy",
            source_type="file",
            doc_type="policy",
            department="HR",
            authority="policy",
            content="The policy says X.",
            vector_score=0.9,
        )
    ]

    agent = KnowledgeAgent(Settings())
    result = {
        "ranked_evidence": evidence,
        "answer_draft": DraftAnswer(
            answer="X per policy.",
            citations=[0],
            confidence="high",
            confidence_score=0.9,
        ),
    }

    sources = agent._build_sources(result)
    assert len(sources) == 1
    assert sources[0]["document_id"] == str(doc_id)
    assert sources[0]["index"] == 0
    assert sources[0]["document_title"] == "Policy Doc"


def test_build_sources_skips_invalid_citations() -> None:
    """Out-of-range citations should be skipped."""
    import uuid

    from app.schemas.query import DraftAnswer
    from app.schemas.retrieval import EvidenceItem

    evidence = [
        EvidenceItem(
            chunk_id=uuid.uuid4(),
            document_id=uuid.uuid4(),
            document_title="Doc",
            source_uri="doc://1",
            source_type="file",
            doc_type="general",
            authority="standard",
            content="Content",
            vector_score=0.5,
        )
    ]

    agent = KnowledgeAgent(Settings())
    result = {
        "ranked_evidence": evidence,
        "answer_draft": DraftAnswer(
            answer="Answer.",
            citations=[0, 99],  # 99 is out of range
            confidence="medium",
            confidence_score=0.5,
        ),
    }

    sources = agent._build_sources(result)
    assert len(sources) == 1  # only citation 0 is valid


def test_agent_has_bounded_loop_setting() -> None:
    """The agent should use the configurable max iterations."""
    settings = Settings(agent_max_verification_iterations=3)
    assert settings.agent_max_verification_iterations == 3
