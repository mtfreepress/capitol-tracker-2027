#!/usr/bin/env bash
set -euo pipefail

# Compatibility wrapper. The legacy normalized-data bridge now lives in the
# interface layer so the main pipeline can call it directly.
python3 -m packages.interface.legacy_normalized "$@"
