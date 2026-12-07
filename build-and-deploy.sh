#!/usr/bin/env bash
set -euo pipefail
PIPELINE_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$PIPELINE_ROOT"
exec python3 scripts/pipeline/run.py --deploy "$@"
