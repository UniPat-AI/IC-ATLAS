#!/bin/bash
set -euo pipefail
bash /solution/run_reference_flow.sh
ic_atlas_checkpoint --note "routed reference design"
echo "Routed reference design delivered and registered."
