#!/usr/bin/env bash
# Deploys Understudy to Cloud Run and provisions Firestore.
#
# NOT RUN FROM THE BUILD SANDBOX — that environment has no `gcloud` CLI and no
# network path to Google Cloud APIs, so this script has not been executed or
# smoke-tested end-to-end. It's written against gcloud's documented command
# syntax, not verified by actually running it. Treat first execution as a
# real test, not a formality — read the output of each step.
#
# Prerequisites (all on your machine, not this sandbox):
#   1. `gcloud auth login` and `gcloud config set project <your-project-id>`
#   2. Billing enabled on the project
#   3. A Gemini API key: https://aistudio.google.com/apikey
set -euo pipefail

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:?Set GOOGLE_CLOUD_PROJECT first, e.g. export GOOGLE_CLOUD_PROJECT=my-project}"
REGION="${REGION:-us-central1}"
SERVICE_NAME="${SERVICE_NAME:-understudy}"
GEMINI_API_KEY="${GEMINI_API_KEY:?Set GEMINI_API_KEY first — get one at https://aistudio.google.com/apikey}"

GEMINI_MODEL="${GEMINI_MODEL:-gemini-3.5-flash-lite}"


echo "==> Enabling required APIs (idempotent if already enabled)"
gcloud services enable \
  run.googleapis.com \
  firestore.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  --project "${PROJECT_ID}"

echo "==> Ensuring a Firestore database exists (native mode, skips if one already exists)"
if ! gcloud firestore databases describe --project "${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud firestore databases create \
    --project "${PROJECT_ID}" \
    --location="${REGION}" \
    --type=firestore-native
else
  echo "    Firestore database already exists — skipping creation."
fi

echo "==> Building and deploying to Cloud Run via Cloud Build"
gcloud run deploy "${SERVICE_NAME}" \
  --source . \
  --project "${PROJECT_ID}" \
  --region "${REGION}" \
  --allow-unauthenticated \
  --set-env-vars "UNDERSTUDY_BACKEND=gcp,UNDERSTUDY_LLM=gemini,GEMINI_MODEL=${GEMINI_MODEL},GOOGLE_CLOUD_PROJECT=${PROJECT_ID},GEMINI_API_KEY=${GEMINI_API_KEY}" \
  --memory 512Mi \
  --min-instances 0 \
  --max-instances 3


echo "==> Done. Service URL:"
gcloud run services describe "${SERVICE_NAME}" \
  --project "${PROJECT_ID}" \
  --region "${REGION}" \
  --format='value(status.url)'

echo ""
echo "Next: open the URL above, run the Alex -> Bailey flow from README's demo"
echo "script, and confirm in the GCP Console that:"
echo "  - Cloud Run > ${SERVICE_NAME} > Logs shows real request traffic"
echo "  - Firestore > Data shows users/{alex,bailey}/skillGraph and org/${SERVICE_NAME:+default-org}/aggregateConfusion"
echo "That confirmation is what the demo video's cloud-proof segment (Section 13, 3:10-3:40) shows on screen."
