#!/bin/bash
set -euo pipefail
H="$(cd "$(dirname "$0")" && pwd)"
exec python3 -B "$H/ldo_measurements.py" "$@"
