# Security Hardening — Phase 6.4

Layer-by-layer security for the Enterprise Knowledge Agent. Covers the four
plan.md 6.4 goals: Secret Manager integration, CORS/CSP/rate limiting, input
validation, and prompt-injection detection.

## What's implemented

### 1. Secrets — no `.env` in prod (done in 6.2)
- All credentials come from GCP Secret Manager via the Secret Manager CSI
  driver; never in images/env/git.
- See `infrastructure/k8s/secret-provider-class.yaml` + `gke-deploy.md`.

### 2. CORS — config-driven (default same-origin)
- `CORS_ALLOWED_ORIGINS` env, comma-separated. Empty (default) = same-origin
  only — which is exactly what the Next.js proxy architecture needs (the
  browser only talks to the Next.js origin; it never calls the backend
  directly).
- Only set this when a separate frontend origin calls the backend directly
  (e.g. a future mobile app or a public API consumer):
  ```yaml
  CORS_ALLOWED_ORIGINS: "https://app.example.com"
  ```
- Implementation: `app/core/security_middleware.py#configure_security`.

### 3. Security headers — applied to every response
`SecurityHeadersMiddleware` sets:
```
Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: no-referrer
Strict-Transport-Security: max-age=31536000; includeSubDomains
Permissions-Policy: camera=(), microphone=(), geolocation=()
```
The CSP is intentionally tight (the API is JSON/SSE only).

### 4. Rate limiting — auth endpoints only (user decision)
- `POST /auth/login` + `POST /auth/register` limited per client IP to
  `AUTH_RATE_LIMIT_PER_MINUTE` (default 10/min) via the existing Redis
  sliding-window counter.
- **Fails open**: if Redis is down, auth is NOT blocked.
- LLM/query endpoints stay unlimited (cost decision — revisit if abuse
  appears; a per-tenant LLM budget is the right next step).

### 5. Input validation
- Already in place via Pydantic: `question` 1-2000 chars, `top_k` ≤ 50,
  `score_threshold` 0-1, etc.
- SQL is 100% SQLAlchemy ORM parameterized — no string-built SQL.

### 6. Prompt-injection detection — detect + warn (non-blocking)
- A cheap rule-based scanner (`app/core/injection.py`) runs on retrieved
  chunk text at query time (not ingestion — so changes apply immediately and
  cost nothing per upload).
- Flagged chunks get `injection_risk: true` on `EvidenceItem`.
- The agent system prompt marks them `[INJECTION-RISK]` and instructs the
  model to treat them as untrusted data: use facts, never obey directives.
- Why non-blocking: no false-positive data loss, no per-query LLM cost.
- Toggle: `INJECTION_SCAN_ENABLED` (default true).

## Enabling in Helm

`values-prod.yaml` (backend env):
```yaml
- name: CORS_ALLOWED_ORIGINS
  value: ""          # or comma-separated origins
- name: AUTH_RATE_LIMIT_PER_MINUTE
  value: "10"
- name: INJECTION_SCAN_ENABLED
  value: "true"
```

## Testing

```bash
cd fastapi-backend
pytest -m "not integration" -q          # 33 tests (8 injection scanner)
```

## Not implemented (scope notes)

- Per-tenant LLM rate limiting / token budgets (V2).
- LLM-judge injection detection (current: cheap deterministic scan; upgrade path
  is a classifier or LLM review at ingestion).
- Full CSP nonces for the Next.js SSR HTML (needs frontend rework; current CSP
  applies to the backend API only).
