"""Evidence engine: scores evidence by 6 factors.

Evidence Score = Authority × Freshness × Relevance × Specificity ×
                 Corroboration × Version Validity

All factors are normalized to [0, 1]. Weights are configurable via Settings.
"""

import logging
import math
import re
from datetime import UTC, datetime

from app.core.config import Settings, get_settings
from app.schemas.retrieval import EvidenceItem

logger = logging.getLogger(__name__)

# Authority weights: policy > SOP > standard > guideline > informational
AUTHORITY_WEIGHTS: dict[str, float] = {
    "policy": 1.0,
    "sop": 0.9,
    "standard": 0.8,
    "guideline": 0.7,
    "informational": 0.5,
    "slack": 0.4,
    "email": 0.3,
    "chat": 0.3,
}

# Freshness half-life in days: score decays by half after this period
FRESHNESS_HALF_LIFE_DAYS = 365.0

# Specificity: section depth bonus
SECTION_DEPTH_BONUS = 0.1


class EvidenceEngine:
    """Computes the 6-factor evidence score for retrieved items."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    def score(self, evidence: list[EvidenceItem], query: str) -> list[EvidenceItem]:
        """Score all evidence items and sort by composite score descending."""
        for item in evidence:
            item.authority_score = self._authority(item)
            item.freshness_score = self._freshness(item)
            item.relevance_score = self._relevance(item, query)
            item.specificity_score = self._specificity(item)
            item.version_validity_score = self._version_validity(item)
            item.evidence_score = self._composite(item)

        # Corroboration depends on the whole set, so compute after individual scores
        for item in evidence:
            item.corroboration_score = self._corroboration(item, evidence)

        # Recompute composite with corroboration included
        for item in evidence:
            item.evidence_score = self._composite(item)

        evidence.sort(key=lambda e: e.evidence_score, reverse=True)
        return evidence

    def _authority(self, item: EvidenceItem) -> float:
        """Score based on source authority."""
        weight = AUTHORITY_WEIGHTS.get(item.authority.lower(), 0.6)
        return weight

    def _freshness(self, item: EvidenceItem) -> float:
        """Score based on exponential decay from effective_date."""
        base_date = item.effective_date or item.modified_date or datetime.now(UTC)
        now = datetime.now(UTC)
        if base_date.tzinfo is None:
            base_date = base_date.replace(tzinfo=UTC)

        age_days = max(0.0, (now - base_date).total_seconds() / 86400.0)
        # Exponential decay: score = 0.5^(age / half_life)
        return math.pow(0.5, age_days / FRESHNESS_HALF_LIFE_DAYS)

    def _relevance(self, item: EvidenceItem, query: str) -> float:
        """Score based on vector similarity + keyword overlap."""
        # Vector similarity (0-1 from Pinecone cosine)
        vector_component = max(0.0, min(1.0, item.vector_score))

        # Keyword overlap between query and chunk content
        query_terms = set(re.findall(r"\w+", query.lower()))
        content_terms = set(re.findall(r"\w+", item.content.lower()))
        if query_terms:
            overlap = len(query_terms & content_terms) / len(query_terms)
        else:
            overlap = 0.0

        # Blend: 70% vector, 30% keyword
        return 0.7 * vector_component + 0.3 * overlap

    def _specificity(self, item: EvidenceItem) -> float:
        """Score based on chunk granularity and section depth."""
        score = 0.5  # baseline

        # Section path depth adds specificity
        if item.section_path:
            depth = item.section_path.count("/") + 1
            score = min(1.0, score + depth * SECTION_DEPTH_BONUS)

        # Longer chunks with more content are more specific
        content_len = len(item.content)
        if content_len > 500:
            score = min(1.0, score + 0.1)
        elif content_len < 50:
            score = max(0.1, score - 0.1)

        return score

    def _corroboration(self, item: EvidenceItem, evidence: list[EvidenceItem]) -> float:
        """Score based on cross-source agreement within the retrieved set.

        Computed from the retrieved set: if multiple distinct documents
        (different source_uris) are retrieved for the same query, they
        corroborate each other. Items from the same document don't count
        as corroboration.
        """
        distinct_sources = {e.source_uri for e in evidence}
        if len(distinct_sources) <= 1:
            return 0.5  # No corroboration possible — neutral

        # How many distinct sources beyond this item's own?
        other_sources = distinct_sources - {item.source_uri}
        if not other_sources:
            return 0.5

        # Corroboration scales with number of corroborating sources
        # 2 sources → 0.6, 3 → 0.7, 4+ → 0.8
        return min(0.8, 0.5 + 0.1 * len(other_sources))

    def _version_validity(self, item: EvidenceItem) -> float:
        """Score based on version validity: not superseded, not expired."""
        now = datetime.now(UTC)

        # Expired?
        if item.expiration_date:
            exp = item.expiration_date
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=UTC)
            if exp < now:
                item.is_expired = True
                return 0.0

        # Superseded?
        if item.is_superseded:
            return 0.0

        return 1.0

    def _composite(self, item: EvidenceItem) -> float:
        """Compute the composite evidence score."""
        w = self.settings
        score = (
            (item.authority_score ** w.evidence_authority_weight)
            * (item.freshness_score ** w.evidence_freshness_weight)
            * (item.relevance_score ** w.evidence_relevance_weight)
            * (item.specificity_score ** w.evidence_specificity_weight)
            * (item.corroboration_score ** w.evidence_corroboration_weight)
            * (item.version_validity_score ** w.evidence_version_validity_weight)
        )
        return max(0.0, min(1.0, score))
