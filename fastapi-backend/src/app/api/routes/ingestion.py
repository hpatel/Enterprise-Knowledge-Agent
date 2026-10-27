"""Ingestion API routes: connectors, documents, ingestion jobs."""

import uuid
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.db.session import get_session
from app.ingestion.connectors import create_connector, get_connector_types
from app.ingestion.connectors.base import ConnectorDocument
from app.ingestion.service import IngestionService
from app.models.document import ConnectorConfig, Document, IngestionJob
from app.models.user import User
from app.schemas.ingestion import (
    ConnectorCreate,
    ConnectorListResponse,
    ConnectorRead,
    ConnectorUpdate,
    DocumentListResponse,
    DocumentRead,
    IngestionJobRead,
    IngestRequest,
)

router = APIRouter(tags=["ingestion"])


# --- Connector management ---


@router.get("/connectors/types", response_model=list[str])
async def list_connector_types(
    current_user: Annotated[User, Depends(get_current_user)],
) -> list[str]:
    """List supported connector types."""
    return get_connector_types()


@router.post("/connectors", response_model=ConnectorRead, status_code=status.HTTP_201_CREATED)
async def create_connector_config(
    connector_in: ConnectorCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ConnectorRead:
    """Create a connector configuration for the current tenant."""
    # Check for duplicate name
    result = await session.execute(
        select(ConnectorConfig).where(
            ConnectorConfig.tenant_id == current_user.tenant_id,
            ConnectorConfig.name == connector_in.name,
        )
    )
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Connector with this name already exists",
        )

    connector = ConnectorConfig(
        tenant_id=current_user.tenant_id,
        name=connector_in.name,
        connector_type=connector_in.connector_type,
        config=connector_in.config,
        is_enabled=connector_in.is_enabled,
    )
    session.add(connector)
    await session.commit()
    await session.refresh(connector)

    return ConnectorRead.model_validate(connector)


@router.get("/connectors", response_model=ConnectorListResponse)
async def list_connectors(
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ConnectorListResponse:
    """List connector configurations for the current tenant."""
    result = await session.execute(
        select(ConnectorConfig)
        .where(ConnectorConfig.tenant_id == current_user.tenant_id)
        .order_by(ConnectorConfig.created_at.desc())
    )
    connectors = result.scalars().all()

    return ConnectorListResponse(
        connectors=[ConnectorRead.model_validate(c) for c in connectors],
        total=len(connectors),
    )


@router.get("/connectors/{connector_id}", response_model=ConnectorRead)
async def get_connector(
    connector_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ConnectorRead:
    """Get a connector configuration."""
    result = await session.execute(
        select(ConnectorConfig).where(
            ConnectorConfig.id == connector_id,
            ConnectorConfig.tenant_id == current_user.tenant_id,
        )
    )
    connector = result.scalar_one_or_none()

    if not connector:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Connector not found",
        )

    return ConnectorRead.model_validate(connector)


@router.patch("/connectors/{connector_id}", response_model=ConnectorRead)
async def update_connector(
    connector_id: UUID,
    connector_in: ConnectorUpdate,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ConnectorRead:
    """Update a connector configuration."""
    result = await session.execute(
        select(ConnectorConfig).where(
            ConnectorConfig.id == connector_id,
            ConnectorConfig.tenant_id == current_user.tenant_id,
        )
    )
    connector = result.scalar_one_or_none()

    if not connector:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Connector not found",
        )

    update_data = connector_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(connector, field, value)

    await session.commit()
    await session.refresh(connector)

    return ConnectorRead.model_validate(connector)


@router.delete("/connectors/{connector_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_connector(
    connector_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> None:
    """Delete a connector configuration."""
    result = await session.execute(
        select(ConnectorConfig).where(
            ConnectorConfig.id == connector_id,
            ConnectorConfig.tenant_id == current_user.tenant_id,
        )
    )
    connector = result.scalar_one_or_none()

    if not connector:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Connector not found",
        )

    await session.delete(connector)
    await session.commit()


# --- Ingestion jobs ---


@router.post("/ingest", response_model=IngestionJobRead, status_code=status.HTTP_202_ACCEPTED)
async def trigger_ingestion(
    request: IngestRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> IngestionJobRead:
    """Trigger a background ingestion job for a connector."""
    result = await session.execute(
        select(ConnectorConfig).where(
            ConnectorConfig.id == request.connector_id,
            ConnectorConfig.tenant_id == current_user.tenant_id,
        )
    )
    connector_config = result.scalar_one_or_none()

    if not connector_config:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Connector not found",
        )

    if not connector_config.is_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Connector is disabled",
        )

    # Create job record
    job = IngestionJob(
        tenant_id=current_user.tenant_id,
        connector_id=connector_config.id,
        status="pending",
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)

    # Dispatch to Celery
    from app.worker.tasks import ingest_connector_task

    ingest_connector_task.delay(
        str(current_user.tenant_id),
        str(connector_config.id),
        str(job.id),
    )

    return IngestionJobRead.model_validate(job)


@router.get("/ingest/{job_id}", response_model=IngestionJobRead)
async def get_ingestion_job(
    job_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> IngestionJobRead:
    """Get the status of an ingestion job."""
    result = await session.execute(
        select(IngestionJob).where(
            IngestionJob.id == job_id,
            IngestionJob.tenant_id == current_user.tenant_id,
        )
    )
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingestion job not found",
        )

    return IngestionJobRead.model_validate(job)


@router.get("/ingest", response_model=list[IngestionJobRead])
async def list_ingestion_jobs(
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
    limit: int = Query(20, ge=1, le=100),
) -> list[IngestionJobRead]:
    """List recent ingestion jobs for the current tenant."""
    result = await session.execute(
        select(IngestionJob)
        .where(IngestionJob.tenant_id == current_user.tenant_id)
        .order_by(IngestionJob.created_at.desc())
        .limit(limit)
    )
    jobs = result.scalars().all()

    return [IngestionJobRead.model_validate(job) for job in jobs]


# --- Direct file upload ---


@router.post("/ingest/upload", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: Annotated[UploadFile, File(...)],
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
    title: str | None = Form(None),
    doc_type: str = Form("general"),
    department: str | None = Form(None),
    author: str | None = Form(None),
    version: str | None = Form(None),
    authority: str = Form("standard"),
) -> DocumentRead:
    """Upload a document directly for ingestion."""
    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty file",
        )

    mime_type = file.content_type or "application/octet-stream"
    doc_title = title or file.filename or "untitled"

    connector_doc = ConnectorDocument(
        source_uri=f"upload:{file.filename or uuid.uuid4()}",
        title=doc_title,
        content=content,
        mime_type=mime_type,
        source_type="upload",
        author=author,
        metadata={
            "doc_type": doc_type,
            "department": department,
            "version": version,
            "authority": authority,
        },
    )

    service = IngestionService()
    document = await service.ingest_document(str(current_user.tenant_id), connector_doc)

    return DocumentRead.model_validate(document)


# --- Documents ---


@router.get("/documents", response_model=DocumentListResponse)
async def list_documents(
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: str | None = Query(None, alias="status"),
    doc_type: str | None = Query(None),
) -> DocumentListResponse:
    """List documents for the current tenant."""
    offset = (page - 1) * page_size

    filters = [Document.tenant_id == current_user.tenant_id]
    if status_filter:
        filters.append(Document.status == status_filter)
    if doc_type:
        filters.append(Document.doc_type == doc_type)

    count_result = await session.execute(
        select(func.count()).select_from(Document).where(*filters)
    )
    total = count_result.scalar_one()

    result = await session.execute(
        select(Document)
        .where(*filters)
        .order_by(Document.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    documents = result.scalars().all()

    return DocumentListResponse(
        documents=[DocumentRead.model_validate(d) for d in documents],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/documents/{document_id}", response_model=DocumentRead)
async def get_document(
    document_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> DocumentRead:
    """Get a document by ID."""
    result = await session.execute(
        select(Document).where(
            Document.id == document_id,
            Document.tenant_id == current_user.tenant_id,
        )
    )
    document = result.scalar_one_or_none()

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    return DocumentRead.model_validate(document)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
) -> None:
    """Delete a document and remove it from the vector store."""
    service = IngestionService()
    deleted = await service.delete_document(str(current_user.tenant_id), str(document_id))

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )