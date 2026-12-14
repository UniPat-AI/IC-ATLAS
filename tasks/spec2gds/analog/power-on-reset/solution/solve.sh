#!/bin/bash
set -e
H="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$H/layout.gds.gz" ]; then
  gunzip -c "$H/layout.gds.gz" > /app/layout.gds
else
  cp "$H/layout.gds" /app/layout.gds
fi
echo "oracle installed reference GDS -> /app/layout.gds"

ic_atlas_checkpoint --note "reference GDS"
