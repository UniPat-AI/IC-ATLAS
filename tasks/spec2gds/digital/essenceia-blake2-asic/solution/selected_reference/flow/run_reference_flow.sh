#!/bin/bash
# Private oracle/maintenance input. Never installed in an agent image.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
sha256sum --check reference_flow.sha256
REFERENCE_ROOT=$(mktemp -d /tmp/ic-atlas-reference.XXXXXXXX)
tar -xzf reference_flow.tar.gz -C "$REFERENCE_ROOT"
export IC_ATLAS_REFERENCE_FLOW="$REFERENCE_ROOT/flow"
case "${1:-}" in
    --prepare-only) echo "$IC_ATLAS_REFERENCE_FLOW"; exit 0 ;;
    '') ;;
    *) echo "usage: run_reference_flow.sh [--prepare-only]" >&2; exit 2 ;;
esac
bash ./reference_flow.sh
