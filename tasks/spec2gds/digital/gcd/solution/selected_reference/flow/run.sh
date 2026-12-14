#!/bin/bash
# Full build: synthesis -> place & route. Logs to $FLOW_OUT (default /app/out).
set -e
source /OpenROAD-flow-scripts/env.sh >/dev/null
OUT=${FLOW_OUT:-/app/out}
mkdir -p $OUT
export SYN_OUT=${SYN_OUT:-$OUT/1_synth.v}
export FLOW_NETLIST=$SYN_OUT
yosys -q -c /app/flow/synth.tcl > $OUT/synth.log 2>&1
openroad -exit /app/flow/flow.tcl > $OUT/flow.log 2>&1
