"""Unit tests for the EvidenceEngine scoring."""

import uuid
from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.retrieval.evidence import EvidenceEngine
from app.schemas.retrieval import EvidenceItem


def _make_evidence(
    *,
    authority: str = "standard",
    effective_date: datetime | None = None,
    expiration_date: datetime | None = None,
    vector_score: float = 0.8,
    content: str = "The refund policy allows returns within 30 days of purchase.",
    source_uri: str = "doc://1",
    section_path: str | None = "Section 1",
) -> EvidenceItem:
    return EvidenceItem(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="Test Doc",
        source_uri=source_uri,
        source_type="file",
        doc_type="policy",
        department="HR",
        authority=authority,
        effective_date=effective_date,
        expiration_date=expiration_date,
        section_path=section_path,
        content=content,
        vector_score=vector_score,
    )


def test_authority_weights_ordered() -> None:
    """Policy should score higher than slack."""
    engine = EvidenceEngine(Settings())
    policy = _make_evidence(authority="policy")
    slack = _make_evidence(authority="slack")

    assert engine._authority(policy) > engine._authority(slack)


def test_freshness_decays_with_age() -> None:
    """Older documents should have lower freshness."""
    engine = EvidenceEngine(Settings())
    now = datetime.now(UTC)
    recent = _make_evidence(effective_date=now - timedelta(days=30))
    old = _make_evidence(effective_date=now - timedelta(days=730))

    assert engine._freshness(recent) > engine._freshness(old)


def test_expired_document_scores_zero() -> None:
    """Expired documents should have version_validity = 0."""
    engine = EvidenceEngine(Settings())
    expired = _make_evidence(
        expiration_date=datetime.now(UTC) - timedelta(days=1)
    )

    assert engine._version_validity(expired) == 0.0
    assert expired.is_expired is True


def test_relevance_blends_vector_and_keyword() -> None:
    """Relevance should combine vector score and keyword overlap."""
    engine = EvidenceEngine(Settings())
    item = _make_evidence(vector_score=0.9, content="refund policy returns 30 days")
    score = engine._relevance(item, "refund policy")

    # High vector score + keyword overlap → high relevance
    assert score > 0.7


def test_composite_score_bounds() -> None:
    """Composite score should be within [0, 1]."""
    engine = EvidenceEngine(Settings())
    item = _make_evidence()
    engine.score([item], "refund policy")

    assert 0.0 <= item.evidence_score <= 1.0


def test_corroboration_from_multiple_sources() -> None:
    """Multiple distinct sources should boost corroboration."""
    engine = EvidenceEngine(Settings())
    a = _make_evidence(source_uri="doc://1")
    b = _make_evidence(source_uri="doc://2")
    c = _make_evidence(source_uri="doc://3")

    engine.score([a, b, c], "refund policy")

    assert a.corroboration_score > 0.5


def test_superseded_document_scores_zero() -> None:
    """Superseded documents should have version_validity = 0."""
    engine = EvidenceEngine(Settings())
    item = _make_evidence()
    item.is_superseded = True

    assert engine._version_validity(item) == 0.0
