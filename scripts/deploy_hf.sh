#!/usr/bin/env bash
# Stage the backend and upload it to a Hugging Face Docker Space.
#   usage: scripts/deploy_hf.sh <hf-username>/<space-name>
# Requires: `hf auth login` (a write token), and the Space already created on
# huggingface.co (SDK: Docker). Docker Spaces need PRO or paid hardware, which is
# chosen in the web UI, so this script only uploads.
set -euo pipefail

SPACE="${1:?usage: scripts/deploy_hf.sh <user>/<space>}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

cp "$ROOT/deploy/huggingface/Dockerfile" "$ROOT/deploy/huggingface/README.md" "$STAGE/"
cp "$ROOT/model_router.yaml" "$STAGE/"
# Test-only deps are not needed in the image.
grep -vE '^(pytest|pytest-cov|flake8)$' "$ROOT/requirements.txt" > "$STAGE/requirements.txt"
rsync -a --exclude '__pycache__' --exclude '*.egg-info' "$ROOT/src" "$ROOT/prompts" "$ROOT/rules" "$STAGE/"

hf upload "$SPACE" "$STAGE" . --repo-type space --commit-message "Deploy PRGuard AI backend"

echo
echo "Deployed. Set OPENAI_API_KEY (and optionally PUBLIC_GITHUB_TOKEN) under Settings -> Variables and secrets:"
echo "  https://huggingface.co/spaces/$SPACE/settings"
echo "API URL: https://$(echo "$SPACE" | tr '/' '-' | tr '[:upper:]_.' '[:lower:]--').hf.space"
