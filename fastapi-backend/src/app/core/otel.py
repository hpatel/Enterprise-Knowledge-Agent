"""OpenTelemetry + Prometheus setup for the Enterprise Knowledge Agent.

Enabling observability is opt-in via the Settings flags ``otel_enabled`` and
``metrics_enabled``. When disabled (the local dev default), all functions here
are safe no-ops so the app runs without a collector.

In production (GKE), the backend/worker export OTLP traces/metrics to the
GKE-managed Cloud Operations collector (``google-cloud-otel-collector``), which
forwards to Cloud Trace. Prometheus metrics are additionally exposed on
``/metrics`` and scraped by GKE Managed Prometheus via the
``prometheus.io/scrape`` annotation.
"""

import logging
from typing import Any

from app.core.config import Settings

logger = logging.getLogger(__name__)

# Simple latch so we don't re-init the global SDK more than once per process.
_initialized = False


def init_observability(settings: Settings) -> None:
    """Initialize OpenTelemetry (traces) and Prometheus (metrics) if enabled.

    Safe to call at app startup; no-ops when disabled.
    """
    global _initialized
    if _initialized:
        return
    _initialized = True

    if not settings.otel_enabled and not settings.metrics_enabled:
        return

    try:
        _init_opentelemetry(settings)
    except Exception:
        # Never let observability break the app — log loudly, keep serving.
        logger.exception("OpenTelemetry init failed; continuing without tracing")

    try:
        _init_prometheus(settings)
    except Exception:
        logger.exception("Prometheus init failed; continuing without metrics")


def _init_opentelemetry(settings: Settings) -> None:
    """Configure the OTLP trace exporter + instrumentation libraries."""
    if not settings.otel_enabled:
        return

    from opentelemetry import metrics as otel_metrics
    from opentelemetry import trace as otel_trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    resource = Resource.create(
        {
            "service.name": settings.otel_service_name,
            "service.version": "0.1.0",
            "deployment.environment": settings.environment,
        }
    )

    # Trace provider + batch processor exporting OTLP/gRPC.
    try:
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
            OTLPSpanExporter,
        )

        exporter = OTLPSpanExporter(endpoint=settings.otel_exporter_endpoint, insecure=False)
    except Exception:
        logger.exception(
            "OTLP exporter init failed; using in-memory span processor",
            endpoint=settings.otel_exporter_endpoint,
        )
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor

        exporter = None

    provider = TracerProvider(resource=resource)
    if exporter is not None:
        provider.add_span_processor(BatchSpanProcessor(exporter))
    else:
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor

        # Debug fallback: keep spans in memory (varies by SDK; mostly a no-op).
        provider.add_span_processor(SimpleSpanProcessor(logging_log_exporter()))
    otel_trace.set_tracer_provider(provider)

    # Metrics provider -> OTLP exporter (periodic).
    try:
        from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader

        metric_exporter = OTLPMetricExporter(
            endpoint=settings.otel_exporter_endpoint, insecure=False
        )
        metric_reader = PeriodicExportingMetricReader(metric_exporter, export_interval_millis=30000)
        meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
        otel_metrics.set_meter_provider(meter_provider)
    except Exception:
        logger.exception("OTLP metric exporter init failed; metrics via OTLP disabled")

    # Framework auto-instrumentation (FastAPI, SQLAlchemy, httpx, Redis).
    _enable_instrumentations()


def _enable_instrumentations() -> None:
    """Wire the supported auto-instrumentation libraries (best-effort)."""
    try:

        # FastAPIInstrumentor.instrument_app is called later from main.py with
        # the ASGI app once it's built.
        logger.debug("fastapi instrumentation ready")
    except Exception:
        logger.debug("fastapi instrumentation unavailable", exc_info=True)

    for name in ("sqlalchemy", "httpx", "redis"):
        try:
            if name == "sqlalchemy":
                from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

                SQLAlchemyInstrumentor().instrument()
            elif name == "httpx":
                from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

                HTTPXClientInstrumentor().instrument()
            elif name == "redis":
                from opentelemetry.instrumentation.redis import RedisInstrumentor

                RedisInstrumentor().instrument()
            logger.debug("instrumented %s", name)
        except Exception:
            logger.debug("instrumentation %s unavailable", name, exc_info=True)


def instrument_fastapi(app: Any) -> None:
    """Attach FastAPI auto-instrumentation to an existing ASGI app.

    Called from main.py after the app object exists. Safe no-op when OTel is
    disabled or the instrumentation package isn't installed.
    """
    if not _initialized:
        return
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app)
    except Exception:
        logger.debug("fastapi instrument_app failed", exc_info=True)


def _init_prometheus(settings: Settings) -> None:
    """Set up the global default registry with process/system collectors.

    The http metrics + /metrics endpoint live in app.api.routes.metrics; this
    just ensures the registry is ready and app-level counters exist.
    """
    if not settings.metrics_enabled:
        return

    import prometheus_client

    prometheus_client.REGISTRY  # noqa: B018 — ensure default registry exists


def logging_log_exporter() -> Any:
    """Return a simple span exporter that logs spans (dev fallback)."""
    from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

    class _LogExporter(SpanExporter):
        def export(self, spans: list[Any]) -> SpanExportResult:
            for span in spans:
                logger.debug("otel span: %s (%s)", span.name, span.status)
            return SpanExportResult.SUCCESS

        def shutdown(self) -> None:
            return

    return _LogExporter()
