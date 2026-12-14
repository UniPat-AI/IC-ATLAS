#!/bin/bash
# Install the retained GDS oracle; no source netlist or auxiliary circuit is submitted.
set -eu
H="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$H/layout.gds.gz" ]; then
  gunzip -c "$H/layout.gds.gz" > /app/layout.gds
else
  cp "$H/layout.gds" /app/layout.gds
fi

ic_atlas_checkpoint --note "reference GDS"
