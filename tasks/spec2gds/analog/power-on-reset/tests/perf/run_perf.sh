#!/bin/bash
set -eu
H="$(cd "$(dirname "$0")" && pwd)"
exec python3 "$H/por_measurements.py" "$@"
