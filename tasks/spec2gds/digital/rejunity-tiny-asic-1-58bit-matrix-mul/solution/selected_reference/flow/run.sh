#!/usr/bin/env bash
set -euo pipefail
cd /app
mkdir -p /app/out
rm -f /app/out/local_summary.txt /app/out/validated_odb.sha256
OPENROAD_BIN=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
yosys -c /app/flow/synth.tcl > /app/out/synth.log 2>&1
"$OPENROAD_BIN" -exit /app/flow/flow.tcl > /app/out/flow.log 2>&1
bash /app/flow/verify.sh
