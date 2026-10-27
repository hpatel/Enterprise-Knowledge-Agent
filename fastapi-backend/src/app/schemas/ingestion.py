"""Ingestion, document, and connector schemas."""

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field


# --- Connector schemas ---


class ConnectorCreate(BaseModel):
    """Schema for creating a connector config."""

    name: str = Field(..., min_length=1, max_length=255)
    connector_type: str = Field(..., pattern="^(local_file|google_drive|confluence|slack)$")
    config: dict[str, Any] = Field(default_factory=dict)
    is_enabled: bool = True


class ConnectorUpdate(BaseModel):
    """Schema for updating a connector config."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    config: Optional[dict[str, Any]] = None
    is_enabled: Optional[bool] = None


class ConnectorRead(BaseModel):
    """Schema for reading a connector config."""

    id: UUID
    tenant_id: UUID
    name: str
    connector_type: str
    config: dict[str, Any]
    is_enabled: bool
    last_sync_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ConnectorListResponse(BaseModel):
    """Response schema for listing connectors."""

    connectors: list[ConnectorRead]
    total: int


# --- Document schemas ---


class DocumentRead(BaseModel):
    """Schema for reading a document."""

    id: UUID
    tenant_id: UUID
    connector_id: Optional[UUID] = None
    title: str
    source_uri: str
    source_type: str
    doc_type: str
    department: Optional[str] = None
    author: Optional[str] = None
    version: Optional[str] = None
    created_date: Optional[datetime] = None
    modified_date: Optional[datetime] = None
    effective_date: Optional[datetime] = None
    expiration_date: Optional[datetime] = None
    authority: str
    content_hash: str
    file_size: Optional[int] = None
    mime_type: Optional[str] = None
    status: str
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class DocumentListResponse(BaseModel):
    """Response schema for listing documents."""

    documents: list[DocumentRead]
    total: int
    page: int
    page_size: int


class DocumentChunkRead(BaseModel):
    """Schema for reading a document chunk."""

    id: UUID
    document_id: UUID
    chunk_index: int
    content: str
    section_path: Optional[str] = None
    char_count: int
    vector_id: Optional[str] = None

    class Config:
        from_attributes = True


# --- Ingestion job schemas ---


class IngestRequest(BaseModel):
    """Schema for triggering ingestion."""

    connector_id: UUID


class IngestUploadRequest(BaseModel):
    """Schema for direct file upload ingestion."""

    title: Optional[str] = None
    doc_type: str = "general"
    department: Optional[str] = None
    author: Optional[str] = None
    version: Optional[str] = None
    effective_date: Optional[datetime] = None
    expiration_date: Optional[datetime] = None
    authority: str = "standard"


class IngestionJobRead(BaseModel):
    """Schema for reading an ingestion job."""

    id: UUID
    tenant_id: UUID
    connector_id: Optional[UUID] = None
    status: str
    total_documents: int
    processed_documents: int
    failed_documents: int
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True