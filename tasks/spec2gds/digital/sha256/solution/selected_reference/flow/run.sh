#!/bin/bash
# Reproduce /app/out/6_final.odb: synthesis then place-and-route.
set -e
export PATH=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin:$PATH
mkdir -p /app/out
yosys -q -c /app/flow/synth.tcl -l /app/out/1_synth.log
openroad -exit /app/flow/flow.tcl 2>&1 | tee /app/out/flow.log
