#!/bin/bash
set -euo pipefail

# Refresh the local legislative document archive and optionally deploy document
# changes. This intentionally does not build or deploy the main site.

measure_time() {
    local start_time
    local end_time
    local elapsed_time
    start_time=$(date +%s)
    echo "Running: $@"
    "$@"
    end_time=$(date +%s)
    elapsed_time=$((end_time - start_time))
    echo "Time taken: ${elapsed_time} seconds"
}

echo "Starting document refresh at $(date)"

cd "$(dirname "$0")"

measure_time npm run pipeline:acquire:bills -- --no-parity
measure_time npm run pipeline:acquire:documents
measure_time python3 scripts/pipeline/link_documents.py
measure_time npm run generate-docs

if [ -n "${CAPITOL_S3_BUCKET:-}" ]; then
    deploy_command=(
        npm run pipeline:deploy:documents --
        --bucket "$CAPITOL_S3_BUCKET"
        --prefix "${CAPITOL_DEPLOY_PREFIX:-capitol-tracker-2027}"
    )
    if [ -n "${CAPITOL_CLOUDFRONT_DISTRIBUTION_ID:-}" ]; then
        deploy_command+=(--distribution-id "$CAPITOL_CLOUDFRONT_DISTRIBUTION_ID")
    fi
    measure_time "${deploy_command[@]}"
else
    echo "CAPITOL_S3_BUCKET is not set; skipping document deploy."
fi

echo "Completed document refresh at $(date)"
