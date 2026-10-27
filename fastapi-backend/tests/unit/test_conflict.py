"""Unit tests for the ConflictEngine rule-based detection."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.retrieval.conflict import ConflictEngine
from app.schemas.retrieval import EvidenceItem


def _make_evidence(
    *,
    authority: str = "standard",
    source_type: str = "file",
    department: str | None = "HR",
    effective_date: datetime | None = None,
    content: str = "The refund policy allows returns within 30 days of purchase.",
    title: str = "Test Doc",
) -> EvidenceItem:
    return EvidenceItem(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title=title,
        source_uri=f"doc://{uuid.uuid4()}",
        source_type=source_type,
        doc_type="policy",
        department=department,
        authority=authority,
        effective_date=effective_date,
        content=content,
        vector_score=0.8,
    )


@pytest.mark.asyncio
async def test_no_conflicts_with_single_evidence() -> None:
    """A single evidence item should produce no conflicts."""
    engine = ConflictEngine()
    evidence = [_make_evidence()]

    # Use a dummy session — no DB queries happen with < 2 items
    conflicts = await engine.detect("tenant-1", evidence, None)  # type: ignore[arg-type]

    assert conflicts == []


def test_effective_date_conflict_detected() -> None:
    """Two authoritative docs with different effective dates should conflict."""
    engine = ConflictEngine()
    now = datetime.now(UTC)
    older = _make_evidence(
        authority="policy",
        effective_date=now - timedelta(days=365),
        title="Old Policy",
    )
    newer = _make_evidence(
        authority="policy",
        effective_date=now - timedelta(days=30),
        title="New Policy",
    )

    conflicts = engine._detect_effective_date([older, newer])

    assert len(conflicts) == 1
    assert conflicts[0].conflict_type == "effective_date"
    assert conflicts[0].severity == "medium"


def test_policy_vs_unofficial_conflict_detected() -> None:
    """Policy vs Slack source with overlapping content should conflict."""
    engine = ConflictEngine()
    policy = _make_evidence(
        authority="policy",
        source_type="file",
        content="Refund policy allows returns within 30 days of purchase.",
        title="Refund Policy",
    )
    slack = _make_evidence(
        authority="informational",
        source_type="slack",
        content="Heads up: refunds are now allowed within 30 days of purchase per policy.",
        title="Slack Message",
    )

    conflicts = engine._detect_policy_vs_unofficial([policy, slack])

    assert len(conflicts) == 1
    assert conflicts[0].conflict_type == "policy_vs_unofficial"


def test_cross_department_conflict_detected() -> None:
    """Docs from different departments with overlapping content should conflict."""
    engine = ConflictEngine()
    hr = _make_evidence(
        authority="policy",
        department="HR",
        content="Remote work policy allows 3 days per week from home office.",
        title="HR Remote Policy",
    )
    it = _make_evidence(
        authority="sop",
        department="IT",
        content="Remote work requires VPN access from home office per security policy.",
        title="IT Remote SOP",
    )

    conflicts = engine._detect_cross_department([hr, it])

    assert len(conflicts) == 1
    assert conflicts[0].conflict_type == "cross_department"


def test_no_conflict_same_department() -> None:
    """Docs from the same department should not trigger cross-department conflict."""
    engine = ConflictEngine()
    a = _make_evidence(authority="policy", department="HR", title="Doc A")
    b = _make_evidence(authority="sop", department="HR", title="Doc B")

    conflicts = engine._detect_cross_department([a, b])

    assert conflicts == []
