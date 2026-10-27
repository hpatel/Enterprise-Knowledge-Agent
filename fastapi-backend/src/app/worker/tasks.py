"""Celery tasks for background ingestion."""

import asyncio
import logging
import uuid

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.ingestion.connectors import create_connector
from app.ingestion.service import IngestionService
from app.models.document import ConnectorConfig, IngestionJob
from app.worker import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.worker.ingest_connector", bind=True, max_retries=2)
def ingest_connector_task(
    self,
    tenant_id: str,
    connector_id: str,
    job_id: str | None = None,
) -> dict:
    """Run ingestion for a connector in the background."""
    try:
        result = asyncio.run(_run_ingestion(tenant_id, connector_id, job_id))
        return result
    except Exception as exc:
        logger.exception("Ingestion task failed")
        raise self.retry(exc=exc, countdown=30)


async def _run_ingestion(tenant_id: str, connector_id: str, job_id: str | None) -> dict:
    """Run the ingestion pipeline for a connector."""
    settings = get_settings()
    session_factory = get_session_factory()

    async with session_factory() as session:
        from sqlalchemy import select

        result = await session.execute(
            select(ConnectorConfig).where(ConnectorConfig.id == connector_id)
        )
        connector_config = result.scalar_one_or_none()

        if connector_config is None:
            return {"status": "failed", "error": "Connector config not found"}

        if str(connector_config.tenant_id) != tenant_id:
            return {"status": "failed", "error": "Connector does not belong to tenant"}

        connector = create_connector(
            connector_config.connector_type,
            connector_config.config,
        )

    service = IngestionService(settings)
    job = await service.ingest_connector(
        tenant_id,
        connector,
        connector_config,
        job_id=uuid.UUID(job_id) if job_id else None,
    )

    return {
        "status": job.status,
        "job_id": str(job.id),
        "total": job.total_documents,
        "processed": job.processed_documents,
        "failed": job.failed_documents,
    }