"""Retrieval service: tenant-scoped vector search with metadata filtering.

Queries the vector store (Pinecone) with the tenant namespace, applies
metadata filters, and hydrates results with document metadata from Postgres.
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.providers import (
    VectorSearchResult,
    create_embedding_provider,
    create_vector_store_provider,
)
from app.models.document import Document, DocumentChunk
from app.schemas.retrieval import EvidenceItem, RetrieveRequest

logger = logging.getLogger(__name__)


class RetrievalService:
    """Performs tenant-scoped vector search and hydrates evidence."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self._embedding_provider = None
        self._vector_store = None

    @property
    def embedding_provider(self):
        """Lazy-initialize the embedding provider."""
        if self._embedding_provider is None:
            self._embedding_provider = create_embedding_provider(self.settings)
        return self._embedding_provider

    @property
    def vector_store(self):
        """Lazy-initialize the vector store provider."""
        if self._vector_store is None:
            self._vector_store = create_vector_store_provider(self.settings)
        return self._vector_store

    def _namespace(self, tenant_id: str) -> str:
        """Build the Pinecone namespace for a tenant."""
        return f"tenant-{tenant_id}"

    def _build_filter(self, request: RetrieveRequest) -> dict[str, Any] | None:
        """Build a Pinecone metadata filter from the request."""
        filters: list[dict[str, Any]] = []

        if request.doc_types:
            filters.append({"doc_type": {"$in": request.doc_types}})
        if request.departments:
            filters.append({"department": {"$in": request.departments}})
        if request.authorities:
            filters.append({"authority": {"$in": request.authorities}})
        if request.date_range:
            dr = request.date_range
            if dr.start:
                filters.append({"effective_date": {"$gte": dr.start.isoformat()}})
            if dr.end:
                filters.append({"effective_date": {"$lte": dr.end.isoformat()}})

        if not filters:
            return None
        if len(filters) == 1:
            return filters[0]
        return {"$and": filters}

    async def search(
        self,
        tenant_id: str,
        request: RetrieveRequest,
        session: AsyncSession,
    ) -> list[EvidenceItem]:
        """Search the vector store and return hydrated evidence items."""
        # Embed the query
        query_embedding = await self.embedding_provider.embed_single(request.query)

        # Query the vector store with tenant namespace + filters
        filter_ = self._build_filter(request)
        response = await self.vector_store.query(
            vector=query_embedding,
            namespace=self._namespace(tenant_id),
            top_k=request.top_k,
            filter=filter_,
            include_metadata=True,
        )

        # Filter by score threshold
        results = [r for r in response.results if r.score >= request.score_threshold]

        if not results:
            return []

        # Hydrate with document metadata from Postgres
        return await self._hydrate(tenant_id, results, session)

    async def _hydrate(
        self,
        tenant_id: str,
        results: list[VectorSearchResult],
        session: AsyncSession,
    ) -> list[EvidenceItem]:
        """Hydrate vector results with document metadata from Postgres."""
        # Collect document IDs from results
        doc_ids: set[uuid.UUID] = set()
        chunk_ids: set[uuid.UUID] = set()
        for r in results:
            doc_id = r.metadata.get("document_id")
            if doc_id:
                doc_ids.add(uuid.UUID(doc_id))
            # Chunk ID is the part after the last colon in the vector ID
            # vector_id format: {document_id}:{chunk_index}
            # We look up chunks by document_id + chunk_index instead
            chunk_index = r.metadata.get("chunk_index")
            if doc_id and chunk_index is not None:
                chunk_ids.add(uuid.UUID(doc_id))

        if not doc_ids:
            return []

        # Fetch documents
        doc_result = await session.execute(
            select(Document).where(
                Document.tenant_id == uuid.UUID(tenant_id),
                Document.id.in_(doc_ids),
            )
        )
        documents = {str(d.id): d for d in doc_result.scalars().all()}

        # Fetch chunks for the matched documents
        chunk_result = await session.execute(
            select(DocumentChunk).where(
                DocumentChunk.tenant_id == uuid.UUID(tenant_id),
                DocumentChunk.document_id.in_(doc_ids),
            )
        )
        chunks_by_doc: dict[str, list[DocumentChunk]] = {}
        for c in chunk_result.scalars().all():
            chunks_by_doc.setdefault(str(c.document_id), []).append(c)

        # Build evidence items
        evidence: list[EvidenceItem] = []
        for r in results:
            doc_id = r.metadata.get("document_id")
            if not doc_id:
                continue
            document = documents.get(doc_id)
            if document is None:
                continue

            chunk_index = r.metadata.get("chunk_index")
            chunk = None
            if chunk_index is not None:
                for c in chunks_by_doc.get(doc_id, []):
                    if c.chunk_index == chunk_index:
                        chunk = c
                        break

            evidence.append(
                EvidenceItem(
                    chunk_id=chunk.id if chunk else uuid.UUID(int=0),
                    document_id=document.id,
                    document_title=document.title,
                    source_uri=document.source_uri,
                    source_type=document.source_type,
                    doc_type=document.doc_type,
                    department=document.department,
                    authority=document.authority,
                    version=document.version,
                    effective_date=document.effective_date,
                    expiration_date=document.expiration_date,
                    modified_date=document.modified_date,
                    section_path=chunk.section_path if chunk else None,
                    content=r.text or (chunk.content if chunk else ""),
                    vector_score=r.score,
                    injection_risk=self._scan_injection(r.text or (chunk.content if chunk else "")),
                )
            )

        return evidence

    def _scan_injection(self, content: str) -> bool:
        """Run the prompt-injection scanner over chunk content (when enabled).

        Non-blocking: returns a flag used by the agent to treat the chunk as
        untrusted — it does not remove the chunk from results.
        """
        if not self.settings.injection_scan_enabled:
            return False
        try:
            from app.core.injection import scan_chunk_for_injection

            return scan_chunk_for_injection(content)
        except Exception:
            # Scanner must never break retrieval — fail open (not flagged).
            return False

    async def get_knowledge_date(self, tenant_id: str, session: AsyncSession) -> datetime:
        """Get the knowledge date: the most recent document modified date."""
        result = await session.execute(
            select(Document.modified_date)
            .where(Document.tenant_id == uuid.UUID(tenant_id))
            .order_by(Document.modified_date.desc())
            .limit(1)
        )
        latest = result.scalar_one_or_none()
        return latest or datetime.now(UTC)
