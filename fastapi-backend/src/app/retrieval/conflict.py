"""Conflict engine: detects contradictions between evidence sources.

Rule-based conflict detection (no LLM):
1. Superseded vs current versions (supersedes_document_id)
2. New vs old document (effective date comparison)
3. Policy vs unofficial (Slack/email/chat)
4. Cross-department discrepancies
"""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.schemas.retrieval import ConflictItem, EvidenceItem

logger = logging.getLogger(__name__)

# Authority levels for conflict severity
# Note: "upload" is deliberately NOT in this set — documents uploaded via the
# upload endpoint are official sources (e.g. policies), not unofficial chatter.
UNOFFICIAL_SOURCE_TYPES = {"slack", "email", "chat"}

# Severity thresholds
SEVERITY_HIGH = "high"
SEVERITY_MEDIUM = "medium"
SEVERITY_LOW = "low"


class ConflictEngine:
    """Detects conflicts between evidence items using rules."""

    async def detect(
        self,
        tenant_id: str,
        evidence: list[EvidenceItem],
        session: AsyncSession,
    ) -> list[ConflictItem]:
        """Detect all conflict types across the evidence set."""
        conflicts: list[ConflictItem] = []

        if len(evidence) < 2:
            return conflicts

        conflicts.extend(await self._detect_superseded(tenant_id, evidence, session))
        conflicts.extend(self._detect_effective_date(evidence))
        conflicts.extend(self._detect_policy_vs_unofficial(evidence))
        conflicts.extend(self._detect_cross_department(evidence))

        return conflicts

    async def _detect_superseded(
        self,
        tenant_id: str,
        evidence: list[EvidenceItem],
        session: AsyncSession,
    ) -> list[ConflictItem]:
        """Detect conflicts where a document supersedes another in the set."""
        conflicts: list[ConflictItem] = []

        # Fetch documents that are referenced as superseding
        doc_ids = [e.document_id for e in evidence]
        result = await session.execute(
            select(Document).where(
                Document.tenant_id == uuid.UUID(tenant_id),
                Document.id.in_(doc_ids),
            )
        )
        documents = {str(d.id): d for d in result.scalars().all()}

        # Build supersedes map: superseded_id -> superseding document
        supersedes_map: dict[str, Document] = {}
        for doc in documents.values():
            if doc.supersedes_document_id and str(doc.supersedes_document_id) in documents:
                supersedes_map[str(doc.supersedes_document_id)] = doc

        for item in evidence:
            superseding = supersedes_map.get(str(item.document_id))
            if superseding:
                item.is_superseded = True
                item.superseded_by = superseding.title
                conflicts.append(
                    ConflictItem(
                        conflict_type="superseded_version",
                        severity=SEVERITY_HIGH,
                        description=(
                            f"'{item.document_title}' is superseded by "
                            f"'{superseding.title}'"
                        ),
                        involved_document_ids=[item.document_id, superseding.id],
                        involved_titles=[item.document_title, superseding.title],
                        suggested_resolution=(
                            f"Prefer '{superseding.title}' as the authoritative "
                            "current version."
                        ),
                    )
                )

        return conflicts

    def _detect_effective_date(self, evidence: list[EvidenceItem]) -> list[ConflictItem]:
        """Detect conflicts between documents with different effective dates."""
        conflicts: list[ConflictItem] = []

        # Group evidence by document
        by_doc: dict[str, list[EvidenceItem]] = {}
        for e in evidence:
            by_doc.setdefault(str(e.document_id), []).append(e)

        docs = list(by_doc.values())
        for i in range(len(docs)):
            for j in range(i + 1, len(docs)):
                doc_a = docs[i][0]
                doc_b = docs[j][0]

                # Skip if same document or either has no effective date
                if doc_a.document_id == doc_b.document_id:
                    continue
                if not doc_a.effective_date or not doc_b.effective_date:
                    continue

                # Only flag if dates differ meaningfully (>= 1 day)
                delta = abs((doc_a.effective_date - doc_b.effective_date).total_seconds())
                if delta < 86400:
                    continue

                newer = doc_a if doc_a.effective_date > doc_b.effective_date else doc_b
                older = doc_b if newer is doc_a else doc_a

                # Only flag if both are authoritative (policy/sop/standard)
                if newer.authority not in ("policy", "sop", "standard"):
                    continue
                if older.authority not in ("policy", "sop", "standard"):
                    continue

                conflicts.append(
                    ConflictItem(
                        conflict_type="effective_date",
                        severity=SEVERITY_MEDIUM,
                        description=(
                            f"'{newer.document_title}' (effective "
                            f"{newer.effective_date.date()}) is newer than "
                            f"'{older.document_title}' (effective "
                            f"{older.effective_date.date()}). Both are "
                            "authoritative sources."
                        ),
                        involved_document_ids=[newer.document_id, older.document_id],
                        involved_titles=[newer.document_title, older.document_title],
                        suggested_resolution=(
                            f"Prefer '{newer.document_title}' as it has the more "
                            "recent effective date."
                        ),
                    )
                )

        return conflicts

    def _detect_policy_vs_unofficial(self, evidence: list[EvidenceItem]) -> list[ConflictItem]:
        """Detect conflicts between policy docs and unofficial sources (Slack/email)."""
        conflicts: list[ConflictItem] = []

        policy_items = [
            e for e in evidence if e.authority.lower() in ("policy", "sop", "standard")
        ]
        unofficial_items = [
            e for e in evidence if e.source_type.lower() in UNOFFICIAL_SOURCE_TYPES
        ]

        for policy in policy_items:
            for unofficial in unofficial_items:
                if policy.document_id == unofficial.document_id:
                    continue
                # Check for content overlap (shared significant terms)
                if self._content_overlap(policy.content, unofficial.content):
                    conflicts.append(
                        ConflictItem(
                            conflict_type="policy_vs_unofficial",
                            severity=SEVERITY_MEDIUM,
                            description=(
                                f"'{unofficial.document_title}' (unofficial "
                                f"{unofficial.source_type} source) discusses the "
                                f"same topic as policy '{policy.document_title}'. "
                                "Unofficial sources may contradict policy."
                            ),
                            involved_document_ids=[policy.document_id, unofficial.document_id],
                            involved_titles=[policy.document_title, unofficial.document_title],
                            suggested_resolution=(
                                f"Treat '{policy.document_title}' as authoritative; "
                                "verify unofficial claims against it."
                            ),
                        )
                    )

        return conflicts

    def _detect_cross_department(self, evidence: list[EvidenceItem]) -> list[ConflictItem]:
        """Detect discrepancies between documents from different departments."""
        conflicts: list[ConflictItem] = []

        # Group by department
        by_dept: dict[str, list[EvidenceItem]] = {}
        for e in evidence:
            if e.department:
                by_dept.setdefault(e.department.lower(), []).append(e)

        depts = list(by_dept.keys())
        for i in range(len(depts)):
            for j in range(i + 1, len(depts)):
                dept_a_items = by_dept[depts[i]]
                dept_b_items = by_dept[depts[j]]

                for item_a in dept_a_items:
                    for item_b in dept_b_items:
                        if item_a.document_id == item_b.document_id:
                            continue
                        # Only flag authoritative docs
                        if item_a.authority not in ("policy", "sop", "standard"):
                            continue
                        if item_b.authority not in ("policy", "sop", "standard"):
                            continue
                        if self._content_overlap(item_a.content, item_b.content):
                            conflicts.append(
                                ConflictItem(
                                    conflict_type="cross_department",
                                    severity=SEVERITY_LOW,
                                    description=(
                                        f"'{item_a.document_title}' ({depts[i]}) and "
                                        f"'{item_b.document_title}' ({depts[j]}) "
                                        "cover overlapping topics from different "
                                        "departments."
                                    ),
                                    involved_document_ids=[
                                        item_a.document_id,
                                        item_b.document_id,
                                    ],
                                    involved_titles=[
                                        item_a.document_title,
                                        item_b.document_title,
                                    ],
                                    suggested_resolution=(
                                        "Coordinate between departments to reconcile "
                                        "overlapping guidance."
                                    ),
                                )
                            )

        return conflicts

    def _content_overlap(self, content_a: str, content_b: str) -> bool:
        """Check if two contents share significant terms (simple heuristic)."""
        import re

        STOPWORDS = {
            "the", "a", "an", "and", "or", "but", "if", "then", "else",
            "for", "of", "to", "in", "on", "with", "by", "at", "from",
            "is", "are", "was", "were", "be", "been", "being", "have",
            "has", "had", "do", "does", "did", "will", "would", "can",
            "could", "should", "may", "might", "must", "shall", "not",
            "no", "yes", "all", "any", "each", "every", "this", "that",
            "these", "those", "it", "its", "as", "per", "within", "over",
            "under", "between", "during", "after", "before", "about",
        }

        def significant_terms(text: str) -> set[str]:
            words = re.findall(r"[a-z][a-z0-9]{2,}", text.lower())
            return {w for w in words if w not in STOPWORDS}

        terms_a = significant_terms(content_a)
        terms_b = significant_terms(content_b)

        if not terms_a or not terms_b:
            return False

        overlap = len(terms_a & terms_b)
        # Require at least 3 shared significant terms
        return overlap >= 3
