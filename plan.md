# Plan: Enterprise Knowledge Intelligence Agent - V1 Implementation

## TL;DR
Build the complete V1 product on top of the Phase 0 foundation. Phase 0 is ~40% complete (config, DB, models, health check, Docker). Critical missing pieces: **auth/tenant middleware**, **provider abstractions (LLM/Embedding/VectorStore)**, **Redis integration**. V1 requires: knowledge ingestion pipeline, retrieval + evidence engine, conflict detection, LangGraph agent with bounded verification loop, and frontend chat UI.

---

## Phase 1: Complete Phase 0 Foundation (Sprint 1-2)
*Prerequisites for all V1 work*

### 1.1 Authentication & Tenant Middleware
- [ ] JWT issuance/validation (`python-jose` or `pyjwt`)
- [ ] Password hashing (`passlib[bcrypt]`)
- [ ] `X-Tenant-ID` header resolution + JWT claim fallback
- [ ] Request-scoped tenant dependency (`get_current_tenant`)
- [ ] Login endpoint: `POST /api/v1/auth/login` → access_token + refresh_token
- [ ] Register endpoint: `POST /api/v1/auth/register` (admin only)
- [ ] Token refresh: `POST /api/v1/auth/refresh`
- [ ] Protected route dependency (`get_current_user`)

### 1.2 Provider Abstractions
- [ ] `core/providers.py` - Protocol definitions:
  - `LLMProvider` (chat, structured_output, stream)
  - `EmbeddingProvider` (embed, embed_batch)
  - `VectorStoreProvider` (upsert, query, delete, namespace)
- [ ] `OpenAIProvider` implementation (GPT-5 mini, text-embedding-3-small)
- [ ] `PineconeProvider` implementation (tenant-namespaced)
- [ ] Factory functions wired via `Settings` (config-driven)

### 1.3 Redis Integration
- [ ] `db/redis.py` - Async Redis client (`redis.asyncio`)
- [ ] Connection pool, health check
- [ ] Session cache (JWT blacklist, rate limiting)
- [ ] Pub/sub for future agent event streaming

### 1.4 Tenant/User CRUD API
- [ ] `POST /api/v1/tenants` - Create tenant
- [ ] `GET /api/v1/tenants/{id}` - Get tenant
- [ ] `PATCH /api/v1/tenants/{id}` - Update tenant
- [ ] `POST /api/v1/tenants/{id}/users` - Create user in tenant
- [ ] `GET /api/v1/tenants/{id}/users` - List users
- [ ] Alembic migration for any new fields

### 1.5 Frontend Auth Foundation
- [ ] JWT storage (httpOnly cookie or secure localStorage)
- [ ] Login page (`/login`)
- [ ] Protected route wrapper
- [ ] Tenant context provider (React Context)
- [ ] React Query / SWR setup for server state

---

## Phase 2: Knowledge Ingestion Pipeline (Sprint 3-4)

### 2.1 Document Models & Schema
- [ ] Alembic migration: `documents`, `document_chunks`, `connectors` tables
- [ ] Models: `Document`, `DocumentChunk`, `ConnectorConfig`
- [ ] Fields: title, source, author, created/modified/effective/expiration dates, version, doc_type, department, permissions, authority, supersedes relationships

### 2.2 Connector Framework
- [ ] `KnowledgeConnector` protocol (list, fetch, watch)
- [ ] Implementations: `LocalFileConnector` (PDF/DOCX/TXT), `GoogleDriveConnector`, `ConfluenceConnector`, `SlackConnector`
- [ ] Connector registry + factory
- [ ] Config-driven connector management API

### 2.3 Document Processing
- [ ] `DocumentProcessor` - text extraction (pdfplumber, python-docx)
- [ ] Metadata extraction (dates, version, author from doc properties)
- [ ] `Chunker` - semantic chunking (by heading/section), configurable size/overlap
- [ ] Chunk metadata preservation (section path, page numbers)

### 2.4 Embedding & Indexing
- [ ] `IngestionService` - orchestrate: fetch → process → chunk → embed → upsert
- [ ] Tenant-namespaced Pinecone upsert
- [ ] Background worker (Celery + Redis or FastAPI BackgroundTasks)
- [ ] Idempotent re-ingestion (hash-based change detection)
- [ ] Ingestion status tracking (pending/processing/completed/failed)

### 2.5 Ingestion API
- [ ] `POST /api/v1/ingest` - Trigger ingestion (connector + config)
- [ ] `GET /api/v1/ingest/{job_id}` - Status
- [ ] `GET /api/v1/documents` - List documents (tenant-scoped)
- [ ] `DELETE /api/v1/documents/{id}` - Delete + remove from vector store

---

## Phase 3: Retrieval & Evidence Engine (Sprint 5-6)

### 3.1 Retrieval Service
- [ ] `RetrievalService` - tenant-scoped vector search
- [ ] Hybrid search: vector + BM25 (Pinecone hybrid)
- [ ] Configurable top-k, score thresholds
- [ ] Metadata filtering (date range, doc_type, department, version validity)

### 3.2 Evidence Scoring (EvidenceEngine)
- [ ] `EvidenceEngine` - score evidence by:
  - Authority (source weight: policy > SOP > Slack > email)
  - Freshness (exponential decay from effective_date)
  - Relevance (vector similarity + keyword overlap)
  - Specificity (chunk granularity, section depth)
  - Corroboration (cross-source agreement)
  - Version validity (not superseded, not expired)
- [ ] Formula: `Evidence Score = Authority × Freshness × Relevance × Specificity × Corroboration × Version Validity`
- [ ] All weights configurable via Settings / tenant config

### 3.3 Conflict Detection (ConflictEngine)
- [ ] `ConflictEngine` - identify contradictions:
  - Policy vs unofficial (Slack/email)
  - New vs old document (effective date comparison)
  - Cross-department discrepancies
  - Superseded vs current versions
- [ ] Output: structured conflict objects with severity, involved sources, suggested resolution

### 3.4 Retrieval API
- [ ] `POST /api/v1/retrieve` - Query → ranked evidence + conflicts
- [ ] Response: evidence list (with scores), conflicts, knowledge_date

---

## Phase 4: LangGraph Knowledge Agent (Sprint 7-9)

### 4.1 Agent State & Nodes
- [ ] Define `AgentState` (question, retrieved_evidence, conflicts, answer_draft, verification_result, iteration_count)
- [ ] Node 1: `QueryUnderstanding` - decompose, expand, identify intent/entities
- [ ] Node 2: `RetrieveEvidence` - call RetrievalService
- [ ] Node 3: `RankEvidence` - call EvidenceEngine
- [ ] Node 4: `DetectConflicts` - call ConflictEngine
- [ ] Node 5: `DetermineTruth` - synthesize, resolve conflicts, identify gaps
- [ ] Node 6: `GenerateAnswer` - structured output with citations
- [ ] Node 7: `VerifyAnswer` - check against evidence (hallucination, unsupported claims, citation accuracy)

### 4.2 Bounded Verification Loop
- [ ] Max 3 iterations (configurable)
- [ ] Verification failure → regenerate with feedback
- [ ] Track iteration count in state
- [ ] Final response includes: answer, confidence, knowledge_date, sources, conflicts, unresolved_questions

### 4.3 Structured Output
- [ ] Pydantic models for all node outputs
- [ ] Final response schema: `AnswerResponse` (answer, confidence, knowledge_date, sources[], conflicts[], evidence[])

### 4.4 Agent API
- [ ] `POST /api/v1/query` - Streaming response (Server-Sent Events or WebSocket)
- [ ] Request: question, optional filters (date_range, doc_types, departments)
- [ ] Progressive updates: retrieving → ranking → conflicts → generating → verifying → complete

---

## Phase 5: Frontend Chat Interface (Sprint 10-11)

### 5.1 Core Chat UI
- [ ] Chat page (`/chat`) with message history
- [ ] Streaming answer display (progressive tokens)
- [ ] Citations panel (expandable, linked to sources)
- [ ] Confidence badge (High/Medium/Low)
- [ ] Knowledge date display
- [ ] Conflicts panel (if any)

### 5.2 Document Management
- [ ] Document upload page (drag-drop, connector config)
- [ ] Document list with status, metadata
- [ ] Ingestion job monitoring

### 5.3 Tenant Dashboard
- [ ] Tenant settings (connector configs, evidence weights)
- [ ] User management (invite, roles)
- [ ] Usage analytics (queries, documents, costs)

### 5.4 Polish
- [ ] Error boundaries, loading states, empty states
- [ ] Responsive design
- [ ] Accessibility (ARIA, keyboard nav)
- [ ] Dark mode

---

## Phase 6: Infrastructure Hardening (Parallel, Sprint 1-11)

### 6.1 CI/CD
- [ ] GitHub Actions: lint → typecheck (mypy/pyright) → test → build → push to Artifact Registry
- [ ] Frontend: lint → typecheck → test → build → push
- [ ] Automated Alembic migration check

### 6.2 Kubernetes (GKE Autopilot)
- [ ] Helm charts: backend, frontend, worker, ingress
- [ ] ConfigMaps/Secrets from Secret Manager
- [ ] HPA for API, worker deployments
- [ ] Network policies, PodSecurityPolicies

### 6.3 Observability
- [ ] OpenTelemetry instrumentation (traces, metrics, logs)
- [ ] Cloud Trace / Cloud Logging integration
- [ ] Prometheus metrics endpoint
- [ ] Grafana dashboards (latency, error rate, queue depth, token usage)

### 6.4 Security
- [ ] Secret Manager integration (no .env in prod)
- [ ] CORS, CSP, rate limiting
- [ ] Input validation, SQL injection prevention
- [ ] Prompt injection detection in retrieved docs

---

## Relevant Files to Modify/Create

### Backend (fastapi-backend/src/app/)
```
core/
├── providers.py          # NEW - LLM/Embedding/VectorStore protocols + factories
├── security.py           # NEW - JWT, password hashing, auth dependencies
├── tenant.py             # NEW - Tenant resolution middleware/dependency
├── config.py             # EXTEND - add provider settings, evidence weights
api/routes/
├── auth.py               # NEW - login, register, refresh
├── tenants.py            # NEW - tenant CRUD
├── users.py              # NEW - user CRUD
├── ingest.py             # NEW - ingestion triggers, status
├── documents.py          # NEW - document CRUD
├── retrieve.py           # NEW - retrieval endpoint
├── query.py              # NEW - agent query endpoint
services/
├── ingestion.py          # NEW - document processing pipeline
├── retrieval.py          # NEW - tenant-scoped search
├── evidence.py           # NEW - EvidenceEngine
├── conflict.py           # NEW - ConflictEngine
├── agent/                # NEW - LangGraph agent
│   ├── state.py
│   ├── nodes/
│   │   ├── query_understanding.py
│   │   ├── retrieve.py
│   │   ├── rank.py
│   │   ├── conflict.py
│   │   ├── synthesize.py
│   │   ├── generate.py
│   │   └── verify.py
│   ├── graph.py
│   └── schemas.py
schemas/
├── auth.py               # NEW - Token, LoginRequest, RegisterRequest
├── tenant.py             # NEW - TenantCreate/Read/Update
├── user.py               # NEW - UserCreate/Read/Update
├── document.py           # NEW - Document, Chunk, ConnectorConfig
├── ingestion.py          # NEW - IngestionJob, IngestionStatus
├── retrieval.py          # NEW - RetrieveRequest, Evidence, Conflict
└── query.py              # NEW - QueryRequest, AnswerResponse
db/
├── redis.py              # NEW - Async Redis client + helpers
models/
├── document.py           # NEW - Document, DocumentChunk, ConnectorConfig
├── connector.py          # NEW - ConnectorConfig
alembic/versions/
├── 0002_documents.py     # NEW
├── 003_connectors.py     #  NEW
```

### Frontend (frontend/src/)
```
app/
├── login/page.tsx        # NEW
├── chat/page.tsx         # NEW - main chat interface
├── documents/page.tsx    # NEW - document management
├── settings/page.tsx     # NEW - tenant settings
components/
├── chat/
│   ├── Message.tsx
│   ├── CitationsPanel.tsx
│   ├── ConflictsPanel.tsx
│   └── StreamingAnswer.tsx
├── documents/
│   ├── UploadZone.tsx
│   └── DocumentTable.tsx
├── auth/
│   └── ProtectedRoute.tsx
├── ui/                   # NEW - Button, Card, Input, Badge, etc.
lib/
├── api.ts                # EXTEND - add all V1 endpoints
├── auth.ts               # NEW - token management
├── queryClient.ts        # NEW - React Query setup
hooks/
├── useAuth.ts
├── useQuery.ts
├── useDocuments.ts
context/
├── AuthProvider.tsx
├── TenantProvider.tsx
```

### Infrastructure
```
infrastructure/
├── helm/
│   ├── backend/
│   ├── frontend/
│   └── worker/
├── k8s/
│   ├── namespace.yaml
│   ├── ingress.yaml
│   └── network-policies.yaml
.github/workflows/
├── ci.yml
├── cd-staging.yml
├── cd-prod.yml
```

---

## Verification Steps

### Phase 1 Verification
1. `POST /auth/login` returns JWT, `GET /health` works with auth
2. Tenant middleware resolves `X-Tenant-ID` → request.state.tenant_id
3. Provider factory returns correct implementations based on Settings
4. Redis health check passes, session cache works
4. Frontend login → protected route access works

### Phase 2 Verification
1. Upload PDF → chunks created → embeddings in Pinecone (tenant namespace)
2. Re-ingestion of unchanged doc → no duplicate vectors
3. Connector config CRUD works
4. Ingestion job status tracking works

### Phase 3 Verification
1. Query returns ranked evidence with scores
2. Evidence scores change predictably when weights adjusted
3. Conflict engine detects: superseded doc, policy vs Slack, cross-dept
4. Metadata filters (date, type, dept) work correctly

### Phase 4 Verification
1. Agent graph executes all 7 nodes in order
2. Verification loop bounds at 3 iterations
3. Final answer includes citations matching evidence
4. Hallucination detection: unsupported claim → regeneration
5. Conflict in evidence → surfaced in response, not hidden
6. Streaming response works end-to-end

### Phase 5 Verification
1. Chat UI streams answer progressively
2. Citations clickable, link to source preview
3. Conflicts panel shows when conflicts exist
4. Document upload → ingestion → queryable
5. Tenant settings persist evidence weights

### Phase 6 Verification
1. CI pipeline passes on PR
2. Helm deploy to GKE Autopilot works
3. Secrets from Secret Manager (no .env in image)
4. Traces appear in Cloud Trace
5. Load test: 100 concurrent queries < 2s p95

---

## Decisions & Assumptions

| Decision | Rationale |
|----------|-----------|
| **Celery + Redis** for background workers | Mature, scales independently, fits Redis already in stack |
| **Server-Sent Events** for streaming | Simpler than WebSocket, works with HTTP/2, auto-reconnect |
| **Pydantic for all structured output** | Type safety, validation, OpenAPI docs auto-generated |
| **Tenant namespace = Pinecone namespace** | Native isolation, no query-time filtering needed |
| **Evidence weights in Settings (not DB)** | V1 simplicity; can move to tenant config in V2 |
| **Max 3 verification iterations** | Bounded cost/latency; configurable via Settings |
| **Modular monolith** | Avoid premature microservices; components separable later |
| **OpenAI only for V1** | Per spec; provider abstraction enables future swap |

---

## Scope Boundaries

### IN SCOPE (V1)
- Local file, Google Drive, Confluence, Slack connectors
- PDF/DOCX/TXT processing
- Pinecone vector search + hybrid BM25
- Evidence scoring with 6 factors
- Conflict detection (5 types)
- LangGraph agent with 7 nodes + bounded verification
- Streaming chat UI with citations/conflicts
- JWT auth + tenant isolation
- GKE Autopilot deployment

### OUT OF SCOPE (V2+)
- SharePoint, Notion, GitHub, Salesforce, Zendesk connectors
- Cross-encoder reranking (Cohere)
- Advanced auth (SSO/SAML/OIDC)
- Multi-modal (images, tables)
- Agent-to-agent collaboration
- Fine-tuned embeddings
- Real-time Slack/Confluence sync (webhooks)
- Advanced analytics dashboard
- Cost optimization (caching, model routing)