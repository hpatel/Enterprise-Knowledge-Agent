# Observability — GKE Cloud Operations (Phase 6.3)

The backend + worker export traces and metrics to GCP Cloud Operations using
**OpenTelemetry** and **GKE Managed Prometheus**. No self-hosted collector or
Grafana is required.

## Architecture

```
Backend/Worker (FastAPI + Celery)
   ├─ OTLP/gRPC (port 443) ──▶ GKE-managed Cloud Operations collector
   │                            └─▶ Cloud Trace  (traces)
   │                            └─▶ Cloud Monitoring (OTLP metrics)
   └─ /metrics (Prometheus text) ──▶ GKE Managed Prometheus (GMP)
                                      └─▶ Cloud Monitoring (prometheus/http metrics)
```

- **Traces**: OpenTelemetry SDK, auto-instrumented (FastAPI, SQLAlchemy, httpx,
  Redis), exported over OTLP to the GKE well-known endpoint
  `google-cloud-otel-collector.googleapis.com:443`.
- **Metrics**:
  - App emits OTLP metrics to the same collector.
  - `/metrics` exposes Prometheus-format text, scraped by GMP via the
    `prometheus.io/scrape: "true"` annotations on the `backend` Service.
- Per AGENTS.md/scope decision: **no LLM-span tracing** (request traces only).

## Enabling

Set these env vars in the Helm `values-prod.yaml` (already done):

```yaml
backend:
  env:
    - name: OTEL_ENABLED
      value: "true"
    - name: OTEL_EXPORTER_ENDPOINT
      value: "google-cloud-otel-collector.googleapis.com:443"
    - name: OTEL_SERVICE_NAME
      value: "enterprise-knowledge-agent-backend"
    - name: METRICS_ENABLED
      value: "true"
  service:
    metricsAnnotations:
      prometheus.io/scrape: "true"
      prometheus.io/path: "/metrics"
      prometheus.io/port: "8000"
```

The k8s Service annotations are how GKE Managed Prometheus discovers the
scrape target (it natively honors `prometheus.io/*`).

## IAM

The runtime GSA needs `roles/cloudtrace.agent` to write traces into Cloud
Trace. `provision.sh` grants it automatically; to add manually:

```bash
gcloud projects add-iam-policy-binding <proj> \
  --member="serviceAccount:enterprise-knowledge-agent@<proj>.iam.gserviceaccount.com" \
  --role="roles/cloudtrace.agent" --project=<proj>
```

## Viewing

- **Cloud Trace**: console → Cloud Trace → View traces. Filter by
  `service.name=enterprise-knowledge-agent-backend`.
- **Cloud Monitoring**: Metrics Explorer. Useful series:
  - `prometheus.googleapis.com/http_server_duration_seconds/histogram` (GMP)
  - `otel` metrics (OTLP pipeline)
- **Logs**: Container logs land in Cloud Logging automatically (GKE), with
  trace IDs available when OTel is enabled.

## Dev mode (local)

Observability defaults to **off** (`otel_enabled=false`, `metrics_enabled=false`).
To sanity-check locally without a collector:

```bash
# Confirm /metrics returns 501-disabled (dev default)
curl localhost:8000/api/v1/metrics
```

To test metrics locally, set `METRICS_ENABLED=true` in the container env, then
`curl localhost:8000/api/v1/metrics` shows Prometheus output.

## Not implemented (scope note)

- LLM/token-level spans in agent nodes (deferred — HTTP request traces only).
- Self-hosted Prometheus/Grafana (using GKE Managed Prometheus + Cloud
  Monitoring dashboards instead).
