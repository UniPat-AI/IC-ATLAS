#!/bin/bash
# Scored DUT: native C-only extraction. Supply-rail integrity DUT (PEX_NO_RESIST=0, set by the
# runner for rc stages): Magic 8.3.483, simplify off, wire R only on the tb/pex_reduce.txt supply nets.
set -euo pipefail
H="$(cd "$(dirname "$0")" && pwd)"
if [ "${PEX_NO_RESIST:-1}" = "0" ]; then
    exec python3 -B "$H/extract_pex_conservative.py" --magic-version 8.3.483 --simplify off "$@"
fi
exec python3 -B "$H/extract_candidate.py" "$@"
