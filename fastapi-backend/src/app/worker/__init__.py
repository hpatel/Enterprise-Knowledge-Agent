"""Celery application for background ingestion jobs."""

from celery import Celery

from app.core.config import get_settings
from app.core.otel import init_observability

settings = get_settings()

# Initialize observability for the worker process (OTel traces + metrics).
init_observability(settings)

celery_app = Celery(
    "enterprise_knowledge_agent",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.worker.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max per task
    task_soft_time_limit=3300,
    broker_connection_retry_on_startup=True,
)


@celery_app.task(name="app.worker.ping")
def ping() -> str:
    """Simple health check task."""
    return "pong"
