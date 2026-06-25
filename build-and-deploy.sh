#!/usr/bin/env bash
set -euo pipefail

BUCKET="${CAPITOL_S3_BUCKET:-projects.montanafreepress.org}"
PREFIX="${CAPITOL_DEPLOY_PREFIX:-capitol-tracker-2027}"
DISTRIBUTION_ID="${CAPITOL_CLOUDFRONT_DISTRIBUTION_ID:-E1G7ISX2SZFY34}"

python3 -m packages.data.release
python3 -m packages.data.validate
python3 scripts/pipeline/parity.py
npm run build

python3 scripts/pipeline/deploy.py \
  --bucket "$BUCKET" \
  --prefix "$PREFIX" \
  --distribution-id "$DISTRIBUTION_ID"
