# GKE Autopilot Deployment Runbook

How to provision and deploy the Enterprise Knowledge Agent to GKE Autopilot,
using **Workload Identity Federation (WIF)** end-to-end — no long-lived JSON
service-account keys anywhere.

## Architecture

```
GitHub Actions ──OIDC──▶ WIF pool (Google) ──impersonate──▶ GSA
                                                              │
                                         roles/cloudsql.client
                                         roles/secretmanager.secretAccessor
                                                              ▼
GKE Autopilot ── Workload Identity (KSA→GSA) ──▶ Cloud SQL Postgres (private IP)
                                                   Memorystore Redis (private IP)
                                                   Secret Manager (CSI mount)
```

- Backend pods mount secrets from **Secret Manager** via the GKE Secret Manager
  CSI driver (files + a materialized k8s Secret `backend-secrets`).
- Data stores (Cloud SQL, Memorystore) live **outside** GKE (AGENTS.md rules
  12–13).
- Secrets are **never** in images, env vars in `values.yaml`, or git.

---

## Prerequisites

1. A GCP project, billing enabled.
2. `gcloud` CLI + `kubectl` (SDK present here).
3. `helm` (installed by CD workflow; for local use: `brew install helm` or
   `curl https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash`).
4. The project added to Artifact Registry + Cloud SQL + Memorystore availability.

Optional but recommended: `gcloud auth application-default login` for ADC.

---

## Step 1 — Provision GCP (one-time)

Run with **your personal gcloud creds** (no keys):

```bash
cd infrastructure
./provision.sh enterprise-knowledge-prod --enable-gke --enable-sql --enable-mem
```

This creates (idempotently):
- APIs: Artifact Registry, GKE, SQL Admin, Redis, Secret Manager, IAM, IAM Credentials
- Artifact Registry repo `eka-images`
- **WIF pool + OIDC provider** for GitHub Actions (`hpatel/enterprise-knowledge-agent`)
- Runtime GSA `enterprise-knowledge-agent@<proj>.iam.gserviceaccount.com`
  with `cloudsql.client` + `secretmanager.secretAccessor` + `cloudtrace.agent`
  + `artifactregistry.writer` (writer is required so the CD workflow can push
  images to Artifact Registry via WIF)
- Grant: WIF principalSet → `roles/iam.workloadIdentityUser` (scoped to that GSA)
- Autopilot cluster `enterprise-knowledge-agent` (WIF pool enabled)
- Secret Manager CSI driver + secret sync enabled (`--enable-secret-manager --enable-secret-sync`)
- Cloud SQL Postgres `eka-postgres` (PG16, Enterprise edition, `db-f1-micro` shared-core) + db `knowledge_agent` + user `eka`
  (password auto-stored in Secret Manager as `postgres-password`)
- Memorystore Redis `eka-redis`

**Note on VPC peering:** Cloud SQL private IP and Memorystore require VPC
peering with the cluster's VPC. `provision.sh` creates the instances; follow
the GCP console prompts to set up peering (or run the equivalent `gcloud`). The
private IPs print at the end — put them in `values-prod.yaml`.

**Note on WIF grant:** to grant the GitHub Actions principal impersonation of
the GSA, use the `iam.googleapis.com` prefix and apply via `set-iam-policy`
(gcloud `add-iam-policy-binding` rejects `principalSet` members as "unknown
type"):
```bash
gcloud projects get-iam-policy <proj> --format=json > /tmp/iam.json
# add to bindings: {"role":"roles/iam.workloadIdentityUser","members":[
#   "principalSet://iam.googleapis.com/projects/<NUM>/locations/global/workloadIdentityPools/eka-github-actions/attribute.repository/hpatel/enterprise-knowledge-agent"]}
gcloud projects set-iam-policy <proj> /tmp/iam.json
```
The provision script automates this (pure gcloud + a small JSON merge).

### Create remaining secrets
```bash
echo -n '<long-random-jwt-secret>' | gcloud secrets create jwt-secret \
  --data-file=- --replication-policy=automatic --project=enterprise-knowledge-prod
echo -n '<OPENAI_API_KEY>'  | gcloud secrets create openai-key --data-file=- \
  --project=enterprise-knowledge-prod
echo -n '<PINECONE_API_KEY>'| gcloud secrets create pinecone-key --data-file=- \
  --project=enterprise-knowledge-prod
```

---

## Step 2 — Set cluster + values

1. Copy `values-prod.yaml` and set:
   - `global.project_id`, `global.imageRegistry` (`us-central1-docker.pkg.dev/<proj>/eka-images`)
   - `backend.env` POSTGRES_HOST/REDIS_HOST to the printed private IPs
2. (If you changed the GSA/region) update `serviceAccounts.*.gsa`.

---

## Step 3 — GitHub secrets

In repo → Settings → Secrets and variables → Actions:

| Secret | Value |
|---|---|
| `WIF_PROVIDER` | `projects/PROJECT_ID/locations/global/workloadIdentityPools/eka-github-actions/providers/github-oidc` |
| `PROJECT_ID` | `enterprise-knowledge-prod` |

That's it — no JSON key. The `cd-prod.yml` workflow uses `google-github-actions/auth@v2`
with `workload_identity_provider` + `service_account`.

---

## Step 4 — Deploy

CI runs on every push/PR. CD runs on push to `main`:

Builds → pushes `backend:production` + `frontend:production` → gets cluster creds
→ `helm upgrade --install` → applies SecretProviderClass → verifies rollout.

Manual run: **Actions → CD → Run workflow** (branch `main`).

---

## First deploy gotchas

- **SecretProviderClass** must exist before the backend pods mount `backend-secrets`.
  The CD workflow applies it after deploy; if the first pod crashes on mount, the
  next rollout fixes it (or `kubectl apply` it manually first).
- **Ingress**: `values-prod.yaml` enables ingress with `className: gce`. It
  creates an external LB. Temporary: access via the LB IP. To add a domain,
  reserve a static IP, set `ingress.host`, enable managed cert.
- **PSA**: Autopilot enforces `restricted`. Our workloads set
  `runAsNonRoot`, `allowPrivilegeEscalation: false`, `seccompProfile: RuntimeDefault`.

---

## Troubleshooting

```bash
# Watch pods
kubectl get pods -l app=enterprise-knowledge-agent -w
# Backend logs
kubectl logs -l app=enterprise-knowledge-agent,component=backend --tail=100
# Secret mount sanity
kubectl exec deploy/backend -- ls /secrets
kubectl exec deploy/backend -- cat /secrets/postgres-password
# Check CSI driver / provider class
kubectl get secretproviderclass
kubectl get secret backend-secrets
```

### Common issues

| Symptom | Cause / fix |
|---|---|
| Pod `CrashLoopBackOff` with `driver failed to fetch` | SecretProviderClass references missing secret, or GSA lacks `secretmanager.secretAccessor`. Check `gcloud secrets list` and IAM. |
| `Error mounting secrets-store.csi.k8s.io/...` | CSI driver not enabled; re-run `gcloud container clusters update <cluster> --region=us-central1 --enable-secret-manager --enable-secret-sync` (modern GKE uses these flags, not a filestore addon). |
| Backend can't reach Cloud SQL | VPC peering not complete; private IP wrong. Confirm SQL instance private IP matches `values-prod.yaml`. |
| Ingress IP takes >5min | Normal for GCE ingress. `kubectl get ingress -w`. |
| Helm chart changes not applying | `helm upgrade --install ... --recreate-pods` or bump `ImageTag`. |

---

## Security notes (AGENTS.md rules 6, 10, 11, 14)

- **No JSON keys** — WIF for CI, KSA→GSA for runtime.
- Production secrets only in Secret Manager; images are built from source with
  no secret baked in.
- Postgres/Redis run in Cloud SQL/Memorystore, **not** in GKE.
- Access is via VPC private IPs; no public Postgres/Redis exposure.
