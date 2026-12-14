#!/bin/bash
# Required-deck runner; PERF_TIMEOUT remains the per-stage native budget.
set -eu
H="$(cd "$(dirname "$0")" && pwd)"
exec python3 -B "$H/boundary_runner.py" "$@"
