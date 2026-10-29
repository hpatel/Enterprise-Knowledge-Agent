#!/usr/bin/env bash
#
# Provision GCP infrastructure for the Enterprise Knowledge Agent + a GitHub
# Actions Workload Identity Federation (WIF) pool so CI/CD deploys WITHOUT
# long-lived JSON keys.
#
# Auth: use your personal `gcloud` creds (gcloud auth login). No service-account
# JSON keys are created anywhere. All runtime + CI identities use WIF.
#
# Usage:
#   ./provision.sh enterprise-knowledge-prod --enable-gke --enable-sql --enable-mem
#
# Flags:
#   --enable-gke   create Autopilot cluster + enable Secret Manager CSI addon
#   --enable-sql   create Cloud SQL Postgres (private IP) + db + user
#   --enable-mem   create Memorystore Redis (private IP)
#
# Idempotent: safe to re-run.

set -euo pipefail

PROJECT_ID="${1:?Usage: $0 <project-id> [--enable-*] }"
REGION="${REGION:-us-central1}"

CLUSTER_NAME="enterprise-knowledge-agent"
SQL_INSTANCE="eka-postgres"
SQL_DB="knowledge_agent"
SQL_USER="eka"                  # user for the app; not 'postgres'
MEM_INSTANCE="eka-redis"
AR_REPO="eka-images"

# GitHub repository for WIF.
GITHUB_ORG="${GITHUB_ORG:-hpatel}"
GITHUB_REPO="${GITHUB_REPO:-enterprise-knowledge-agent}"

# Runtime GSA used by backend + worker KSAs (Cloud SQL, Secret Manager).
GSA_NAME="enterprise-knowledge-agent"
GSA_EMAIL="${GSA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
GSA_FULL="serviceAccount:${GSA_EMAIL}"

echo "=== Provisioning project: ${PROJECT_ID} in ${REGION} ==="

# --- 1. APIs ----------------------------------------------------------------
echo ""
echo "[1/8] Enable APIs"
gcloud services enable \
  artifactregistry.googleapis.com \
  cloudresourcemanager.googleapis.com \
  iam.googleapis.com \
  iamcredentials.googleapis.com \
  container.googleapis.com \
  sqladmin.googleapis.com \
  redis.googleapis.com \
  secretmanager.googleapis.com \
  --project="${PROJECT_ID}"

# --- 2. Artifact Registry ---------------------------------------------------
echo ""
echo "[2/8] Artifact Registry"
if ! gcloud artifacts repositories describe "${AR_REPO}" --location="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud artifacts repositories create "${AR_REPO}" \
    --repository-format=docker --location="${REGION}" \
    --description="Enterprise Knowledge Agent images" --project="${PROJECT_ID}"
fi
IMAGE_REGISTRY="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}"
echo "Image registry: ${IMAGE_REGISTRY}"

# --- 3. WIF pool for GitHub Actions (no keys) -------------------------------
echo ""
echo "[3/8] Workload Identity Federation pool"
POOL_LOCATION="global"
# GCP WorkloadIdentityPool IDs are limited to 4-32 chars, [a-z0-9-].
# "hpatel-enterprise-knowledge-agent" is 34 chars — too long, so use a short name.
POOL_NAME="eka-github-actions"
POOL_FULL="projects/${PROJECT_ID}/locations/global/workloadIdentityPools/${POOL_NAME}"

if ! gcloud iam workload-identity-pools describe "${POOL_NAME}" \
    --location="${POOL_LOCATION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud iam workload-identity-pools create "${POOL_NAME}" \
    --location="${POOL_LOCATION}" --display-name="GitHub Actions" --project="${PROJECT_ID}"
fi

PROVIDER_NAME="github-oidc"
if ! gcloud iam workload-identity-pools providers describe "${PROVIDER_NAME}" \
    --workload-identity-pool="${POOL_NAME}" --location="${POOL_LOCATION}" \
    --project="${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud iam workload-identity-pools providers create-oidc "${PROVIDER_NAME}" \
    --workload-identity-pool="${POOL_NAME}" --location="${POOL_LOCATION}" \
    --display-name="GitHub Actions OIDC" \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.actor=assertion.actor,attribute.repository=assertion.repository,attribute.repository_owner=assertion.repository_owner" \
    --attribute-condition="assertion.repository_owner == '${GITHUB_ORG}'" \
    --project="${PROJECT_ID}"
fi
POOL_PROVIDER_FULL="${POOL_FULL}/providers/${PROVIDER_NAME}"
echo "Pool provider: ${POOL_PROVIDER_FULL}"

# --- 4. Runtime GSA + roles --------------------------------------------------
echo ""
echo "[4/8] Runtime GSA + IAM"
if ! gcloud iam service-accounts describe "${GSA_EMAIL}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud iam service-accounts create "${GSA_NAME}" \
    --display-name="Enterprise Knowledge Agent runtime" --project="${PROJECT_ID}"
fi
for role in \
  roles/cloudsql.client \
  roles/secretmanager.secretAccessor \
  roles/cloudtrace.agent \
  roles/artifactregistry.createOnPushRepoAdmin \
  roles/artifactregistry.writer; do
  if ! gcloud projects get-iam-policy "${PROJECT_ID}" --flatten="bindings[].members" \
      --filter="bindings.members:${GSA_FULL}" --format="value(bindings.role)" \
      | grep -qx "${role}"; then
    gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
      --member="${GSA_FULL}" --role="${role}" >/dev/null
  fi
done

# Grant the GitHub Actions WIF principalSet permission to impersonate the GSA.
# NB: gcloud's add-iam-policy-binding rejects the principalSet member ("unknown
# type") — the iam.googleapis.com prefix form must be applied via set-iam-policy.
# This is a known gcloud quirk; code it here as a JSON-policy merge.
WIF_MEMBER="principalSet://iam.googleapis.com/${POOL_FULL#projects/}/attribute.repository/${GITHUB_ORG}/${GITHUB_REPO}"
gcloud projects get-iam-policy "${PROJECT_ID}" --format=json > /tmp/eka-iam.json 2>/dev/null || true
python3 - "$WIF_MEMBER" <<'PY' /tmp/eka-iam.json
import json, sys
member = sys.argv[1]
path = sys.argv[2]
try:
    with open(path) as f:
        policy = json.load(f)
except Exception:
    policy = {"bindings": []}
role = "roles/iam.workloadIdentityUser"
bindings = policy.setdefault("bindings", [])
if not any(member in b.get("members", []) for b in bindings if b.get("role") == role):
    bindings.append({"role": role, "members": [member]})
    with open(path, "w") as f:
        json.dump(policy, f, indent=2)
    print("  added WIF binding")
else:
    print("  WIF binding already present")
PY
gcloud projects set-iam-policy "${PROJECT_ID}" /tmp/eka-iam.json >/dev/null 2>&1
rm -f /tmp/eka-iam.json

# --- 5. GKE Autopilot cluster -------------------------------------------------
if [[ "${*}" == *"--enable-gke"* ]]; then
  echo ""
  echo "[5/8] GKE Autopilot cluster"
  if ! gcloud container clusters describe "${CLUSTER_NAME}" --region="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    # Autopilot enables Workload Identity by default (workload pool is
    # automatically <project>.svc.id.goog), so no --workload-pool flag.
    gcloud container clusters create-auto "${CLUSTER_NAME}" \
      --region="${REGION}" --project="${PROJECT_ID}"
    echo "Created cluster: ${CLUSTER_NAME}"
  else
    echo "Cluster exists."
  fi

  # Enable the Secret Manager CSI driver + secret sync.
  # On modern GKE (1.28+/Autopilot) the flag is --enable-secret-manager and
  # --enable-secret-sync (not a filestore addon).
  echo "  Enabling Secret Manager CSI driver + secret sync..."
  gcloud container clusters update "${CLUSTER_NAME}" --region="${REGION}" \
    --enable-secret-manager --enable-secret-sync \
    --project="${PROJECT_ID}" 2>/dev/null || \
  gcloud container clusters create-auto "${CLUSTER_NAME}" \
    --region="${REGION}" --project="${PROJECT_ID}" \
    --enable-secret-manager --enable-secret-sync 2>/dev/null || true

  # Fetch kubeconfig (for kubectl/helm).
  gcloud container clusters get-credentials "${CLUSTER_NAME}" \
    --region="${REGION}" --project="${PROJECT_ID}"
fi

# --- 6. Cloud SQL -------------------------------------------------------------
if [[ "${*}" == *"--enable-sql"* ]]; then
  echo ""
  echo "[6/8] Cloud SQL Postgres"
  if ! gcloud sql instances describe "${SQL_INSTANCE}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    # Cloud SQL PG: shared-core tiers (db-f1-micro) are only valid with the
    # Enterprise edition; PG16 defaults to Enterprise Plus which needs
    # perf-optimized/custom tiers. Explicitly use Enterprise + db-f1-micro.
    gcloud sql instances create "${SQL_INSTANCE}" \
      --database-version=POSTGRES_16 \
      --tier=db-f1-micro \
      --edition=ENTERPRISE \
      --region="${REGION}" \
      --project="${PROJECT_ID}"
  fi

  SQL_PRIVATE_IP=""
  # Associate private IP (requires VPC peering first — see runbook docs).
  SQL_PRIVATE_IP="$(
    gcloud sql instances describe "${SQL_INSTANCE}" --project="${PROJECT_ID}" \
      --format='value(ipAddresses[0].ipAddress)' 2>/dev/null || true
  )"
  echo "  SQL private IP: ${SQL_PRIVATE_IP:-<not set — see runbook for VPC peering>}"

  if ! gcloud sql databases describe "${SQL_DB}" --instance="${SQL_INSTANCE}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud sql databases create "${SQL_DB}" --instance="${SQL_INSTANCE}" --project="${PROJECT_ID}"
  fi

  # Create app user + store password in Secret Manager (no key files).
  if ! gcloud sql users list --instance="${SQL_INSTANCE}" --project="${PROJECT_ID}" \
      --format='value(name)' | grep -qx "${SQL_USER}"; then
    SQL_PW="$(openssl rand -base64 24 | tr -d '/+=' | head -c 20)"
    gcloud sql users create "${SQL_USER}" --instance="${SQL_INSTANCE}" \
      --password="${SQL_PW}" --project="${PROJECT_ID}"
    echo -n "${SQL_PW}" | gcloud secrets create postgres-password --data-file=- \
      --replication-policy=automatic --project="${PROJECT_ID}" 2>/dev/null || \
    echo -n "${SQL_PW}" | gcloud secrets versions add postgres-password \
      --data-file=- --project="${PROJECT_ID}" >/dev/null
    echo "  Created user '${SQL_USER}' + secret 'postgres-password'"
  fi
fi

# --- 7. Memorystore -----------------------------------------------------------
if [[ "${*}" == *"--enable-mem"* ]]; then
  echo ""
  echo "[7/8] Memorystore Redis"
  if ! gcloud redis instances describe "${MEM_INSTANCE}" --region="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud redis instances create "${MEM_INSTANCE}" --size=1 --tier=basic \
      --region="${REGION}" --project="${PROJECT_ID}"
  fi
  echo "  Redis host: $(gcloud redis instances describe "${MEM_INSTANCE}" --region="${REGION}" --project="${PROJECT_ID}" --format='value(host)')"
fi

# --- 8. Summary ------------------------------------------------------------
echo ""
echo "=== Done ==="
echo ""
echo "Image registry : ${IMAGE_REGISTRY}"
echo "Pool provider  : ${POOL_PROVIDER_FULL}"
echo ""
echo "NEXT STEPS:"
echo "  1. Create the remaining secrets in Secret Manager (idempotent):"
echo "       echo -n '<jwt>' | gcloud secrets create jwt-secret --data-file=- --project=${PROJECT_ID}"
echo "       echo -n '<openai>' | gcloud secrets create openai-api-key --data-file=- --project=${PROJECT_ID}"
echo "       echo -n '<pinecone>' | gcloud secrets create pinecone-api-key --data-file=- --project=${PROJECT_ID}"
echo "     (postgres-password is created automatically by provision.sh)"
echo "  2. Set the Cloud SQL + Redis private IPs in"
echo "     infrastructure/helm/enterprise-knowledge-agent/values-prod.yaml"
echo "  3. Create the SecretProviderClass: kubectl apply -f infrastructure/k8s/secret-provider-class.yaml"
echo "  4. Add 'WIF_PROVIDER' to GitHub repo secrets (value above) for the CD workflow."
