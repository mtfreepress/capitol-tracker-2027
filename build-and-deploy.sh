#!/usr/bin/env bash
set -euo pipefail

BUCKET="${CAPITOL_S3_BUCKET:-projects.montanafreepress.org}"
PREFIX="${CAPITOL_DEPLOY_PREFIX:-capitol-tracker-2027}"
DISTRIBUTION_ID="${CAPITOL_CLOUDFRONT_DISTRIBUTION_ID:-E1G7ISX2SZFY34}"
ASSET_PREFIX="${CAPITOL_ASSET_PREFIX:-https://${BUCKET}${PREFIX:+/$PREFIX}}"
export CAPITOL_BASE_PATH="${CAPITOL_BASE_PATH-${PREFIX:+/$PREFIX}}"

if [ "${CAPITOL_SKIP_PREPARE:-0}" != "1" ]; then
  python3 scripts/pipeline/update.py --skip-acquire
fi

CAPITOL_ASSET_PREFIX="$ASSET_PREFIX" python3 scripts/pipeline/build.py

python3 scripts/pipeline/deploy.py \
  --bucket "$BUCKET" \
  --prefix "$PREFIX" \
  --distribution-id "$DISTRIBUTION_ID"

python3 scripts/pipeline/report.py
