#!/bin/bash
set -euo pipefail
H="$(cd "$(dirname "$0")" && pwd)"
cp "$H/layout.gds" /app/layout.gds

ic_atlas_checkpoint --note "reference GDS"
