#!/bin/bash
set -euo pipefail
H="$(cd "$(dirname "$0")" && pwd)"
python3 "$H/extract_pex_conservative.py" --magic-version 8.3.681 --simplify off "$@"
OUT="${2:-pex.spice}"
python3 "$H/canonical_flat_pex.py" "$OUT" "$OUT" || { rm -f "$OUT"; exit 65; }
