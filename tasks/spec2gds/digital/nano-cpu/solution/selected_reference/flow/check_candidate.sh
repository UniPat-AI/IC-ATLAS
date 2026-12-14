#!/usr/bin/env bash
set -euo pipefail
export NANO_OUT=${NANO_OUT:-/app/out}
bash /app/flow/geometry_finish.sh > "$NANO_OUT/geometry_finish.log" 2>&1
bash /app/flow/selfcheck.sh > "$NANO_OUT/selfcheck.log" 2>&1
