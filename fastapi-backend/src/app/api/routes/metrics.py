"""Prometheus metrics endpoint (/metrics)."""

from fastapi import APIRouter, Request, Response
from starlette.responses import PlainTextResponse

router = APIRouter(tags=["metrics"])


@router.get("/metrics")
async def metrics(_request: Request) -> Response:
    """Expose Prometheus-format metrics.

    GKE Managed Prometheus scrapes this via the `prometheus.io/scrape: "true"`
    annotation on the service (see the Helm chart). Returns 501 (not
    implemented) if metrics are disabled.
    """
    from app.core.config import get_settings

    settings = get_settings()
    if not settings.metrics_enabled:
        return PlainTextResponse(
            "metrics disabled",
            status_code=501,
        )

    import prometheus_client

    return Response(
        content=prometheus_client.generate_latest().decode("utf-8"),
        media_type="text/plain",
        headers={
            "Content-Type": prometheus_client.CONTENT_TYPE_LATEST,
        },
    )
