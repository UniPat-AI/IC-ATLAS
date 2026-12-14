#!/bin/bash
set -euo pipefail
H="$(cd "$(dirname "$0")" && pwd)"
exec python3 "$H/extract_pex_conservative.py" --magic-version 8.3.483 --simplify on "$@"
