#!/bin/bash
# Oracle: ship the reference GDS (the upstream open-source layout, flattened
# into a single self-contained cell named 'layout') as /app/layout.gds.
# Oversized layouts are stored gzipped -- GitHub rejects files over 100 MB.
set -e
H="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$H/layout.gds.gz" ]; then
  gunzip -c "$H/layout.gds.gz" > /app/layout.gds
else
  cp "$H/layout.gds" /app/layout.gds
fi
echo "oracle installed reference GDS -> /app/layout.gds"

ic_atlas_checkpoint --note "reference GDS"
