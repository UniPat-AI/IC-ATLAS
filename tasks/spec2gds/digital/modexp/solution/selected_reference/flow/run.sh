#!/bin/bash
# /app/flow/run.sh -- synth + PnR.  Usage: run.sh [outdir]   (env knobs pass through)
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
OUT=${1:-/app/out}
mkdir -p $OUT
cd $OUT
export SYNTH_OUT=$OUT/1_synth.v FLOW_NETLIST=$OUT/1_synth.v FLOW_OUT=$OUT
yosys -q -c /app/flow/synth.tcl -l $OUT/synth.log >/dev/null 2>&1 || { echo "SYNTH FAILED"; exit 1; }
grep "Chip area" $OUT/synth_stat.txt
openroad -exit /app/flow/flow.tcl > $OUT/flow.log 2>&1
grep -q "FLOW DONE" $OUT/flow.log || { echo "FLOW FAILED"; tail -20 $OUT/flow.log; exit 1; }
grep -E "^worst slack|^Design area" $OUT/flow.log
