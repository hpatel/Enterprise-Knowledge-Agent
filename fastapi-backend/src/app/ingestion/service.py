"""Ingestion service: orchestrates fetch → process → chunk → embed → upsert.

Handles idempotent re-ingestion via content hashing and tracks document
status through the pipeline.
"""

import hashlib
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.providers import (
    create_embedding_provider,
    create_vector_store_provider,
)
from app.db.session import get_session_factory
from app.ingestion.chunker import Chunker
from app.ingestion.connectors.base import ConnectorDocument, KnowledgeConnector
from app.ingestion.processor import DocumentProcessor
from app.models.document import ConnectorConfig, Document, DocumentChunk, IngestionJob

logger = logging.getLogger(__name__)


class IngestionService:
    """Orchestrates the document ingestion pipeline."""

    def __init__(
        self,
        settings: Settings | None = None,
        processor: DocumentProcessor | None = None,
        chunker: Chunker | None = None,
    ):
        self.settings = settings or get_settings()
        self.processor = processor or DocumentProcessor()
        self.chunker = chunker or Chunker()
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

    async def ingest_connector(
        self,
        tenant_id: str,
        connector: KnowledgeConnector,
        connector_config: ConnectorConfig | None = None,
        job_id: uuid.UUID | None = None,
    ) -> IngestionJob:
        """Run ingestion for a connector: list docs, then ingest each."""
        session_factory = get_session_factory()

        async with session_factory() as session:
            if job_id:
                job = await session.get(IngestionJob, job_id)
                if job is None:
                    job = IngestionJob(
                        tenant_id=uuid.UUID(tenant_id),
                        connector_id=connector_config.id if connector_config else None,
                        status="processing",
                    )
                    session.add(job)
            else:
                job = IngestionJob(
                    tenant_id=uuid.UUID(tenant_id),
                    connector_id=connector_config.id if connector_config else None,
                    status="processing",
                )
                session.add(job)
            await session.commit()
            await session.refresh(job)

        try:
            documents = await connector.list_documents()
            total = len(documents)

            async with session_factory() as session:
                job = await session.get(IngestionJob, job.id)
                job.total_documents = total
                await session.commit()

            for doc_meta in documents:
                try:
                    doc = await connector.fetch_document(doc_meta["source_uri"])
                    await self.ingest_document(tenant_id, doc, connector_config)
                    async with session_factory() as session:
                        job = await session.get(IngestionJob, job.id)
                        job.processed_documents += 1
                        await session.commit()
                except Exception as e:
                    logger.exception("Failed to ingest document %s", doc_meta.get("source_uri"))
                    async with session_factory() as session:
                        job = await session.get(IngestionJob, job.id)
                        job.failed_documents += 1
                        await session.commit()

            async with session_factory() as session:
                job = await session.get(IngestionJob, job.id)
                job.status = "completed"
                job.completed_at = datetime.now(timezone.utc)
                await session.commit()
                await session.refresh(job)

            return job

        except Exception as e:
            logger.exception("Ingestion job failed")
            async with session_factory() as session:
                job = await session.get(IngestionJob, job.id)
                job.status = "failed"
                job.error_message = str(e)
                await session.commit()
                await session.refresh(job)
            return job

    async def ingest_document(
        self,
        tenant_id: str,
        doc: ConnectorDocument,
        connector_config: ConnectorConfig | None = None,
    ) -> Document:
        """Ingest a single document: process, chunk, embed, upsert."""
        session_factory = get_session_factory()

        # Process the document
        processed = await self.processor.process(doc)

        # Check for existing document with same content hash (idempotent)
        async with session_factory() as session:
            existing = await session.execute(
                select(Document).where(
                    Document.tenant_id == uuid.UUID(tenant_id),
                    Document.source_uri == processed.source_uri,
                )
            )
            existing_doc = existing.scalar_one_or_none()

            if existing_doc and existing_doc.content_hash == processed.content_hash:
                # Already ingested with same content — skip
                logger.info("Document unchanged, skipping: %s", processed.source_uri)
                return existing_doc

            # Create or update document record
            if existing_doc:
                document = existing_doc
                document.status = "processing"
                document.content_hash = processed.content_hash
                document.title = processed.title
                document.author = processed.author
                document.doc_type = processed.doc_type
                document.department = processed.department
                document.version = processed.version
                document.authority = processed.authority
                document.effective_date = processed.effective_date
                document.expiration_date = processed.expiration_date
                document.modified_date = processed.modified_date
                document.file_size = len(doc.content)
                document.mime_type = doc.mime_type
                document.error_message = None
                # Delete old chunks
                await session.execute(
                    DocumentChunk.__table__.delete().where(
                        DocumentChunk.document_id == document.id
                    )
                )
            else:
                document = Document(
                    tenant_id=uuid.UUID(tenant_id),
                    connector_id=connector_config.id if connector_config else None,
                    title=processed.title,
                    source_uri=processed.source_uri,
                    source_type=processed.source_type,
                    doc_type=processed.doc_type,
                    department=processed.department,
                    author=processed.author,
                    version=processed.version,
                    created_date=processed.created_date,
                    modified_date=processed.modified_date,
                    effective_date=processed.effective_date,
                    expiration_date=processed.expiration_date,
                    authority=processed.authority,
                    content_hash=processed.content_hash,
                    file_size=len(doc.content),
                    mime_type=doc.mime_type,
                    status="processing",
                )
                session.add(document)
                await session.commit()
                await session.refresh(document)

        # Chunk the document
        chunks = self.chunker.chunk(processed)

        # Embed chunks in batches
        texts = [c.content for c in chunks]
        embeddings: list[list[float]] = []
        if texts:
            try:
                embedding_response = await self.embedding_provider.embed(texts)
                embeddings = embedding_response.embeddings
            except Exception as e:
                logger.warning("Embedding failed, storing chunks without vectors: %s", e)
                embeddings = [[] for _ in texts]

        # Upsert to vector store (if embeddings available)
        namespace = self._namespace(tenant_id)
        vector_ids: list[str] = []
        if embeddings and embeddings[0]:
            try:
                vectors = []
                for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
                    vector_id = f"{document.id}:{i}"
                    # Pinecone metadata does not accept None values — omit nulls
                    metadata: dict[str, Any] = {
                        "document_id": str(document.id),
                        "tenant_id": tenant_id,
                        "chunk_index": i,
                        "text": chunk.content,
                        "title": processed.title,
                        "source_uri": processed.source_uri,
                        "doc_type": processed.doc_type,
                        "authority": processed.authority,
                    }
                    if processed.department:
                        metadata["department"] = processed.department
                    if processed.effective_date:
                        metadata["effective_date"] = processed.effective_date.isoformat()
                    if processed.expiration_date:
                        metadata["expiration_date"] = processed.expiration_date.isoformat()

                    vectors.append((vector_id, embedding, metadata))
                    vector_ids.append(vector_id)
                await self.vector_store.upsert(vectors, namespace)
            except Exception as e:
                logger.warning("Vector store upsert failed: %s", e)

        # Store chunks in database
        async with session_factory() as session:
            for i, chunk in enumerate(chunks):
                db_chunk = DocumentChunk(
                    document_id=document.id,
                    tenant_id=uuid.UUID(tenant_id),
                    chunk_index=i,
                    content=chunk.content,
                    section_path=chunk.section_path,
                    char_count=chunk.char_count,
                    vector_id=vector_ids[i] if i < len(vector_ids) else None,
                    embedding_model=self.settings.embedding_model,
                    chunk_metadata=chunk.metadata,
                )
                session.add(db_chunk)

            document = await session.get(Document, document.id)
            document.status = "completed"
            await session.commit()
            await session.refresh(document)

        return document

    async def delete_document(self, tenant_id: str, document_id: str) -> bool:
        """Delete a document and its vectors."""
        session_factory = get_session_factory()

        async with session_factory() as session:
            document = await session.get(Document, uuid.UUID(document_id))
            if not document or str(document.tenant_id) != tenant_id:
                return False

            # Delete vectors from store
            vector_ids = [
                f"{document.id}:{i}" for i in range(len(document.chunks))
            ]
            if vector_ids:
                try:
                    await self.vector_store.delete(vector_ids, self._namespace(tenant_id))
                except Exception as e:
                    logger.warning("Vector delete failed: %s", e)

            await session.delete(document)
            await session.commit()
            return True