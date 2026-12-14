#!/bin/bash
# /app/flow/run.sh [outdir] -- synth + place&route + measurement-SDC check.
# Extra env (CORE_UTIL, PLACE_DENS, ABC_D, ...) passes through.
O=${1:-/app/out}
mkdir -p $O
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
SYN_OUT=$O yosys -q -l $O/synth.log -c /app/flow/synth.tcl > /dev/null || { echo "synth failed"; exit 1; }
FLOW_OUT=$O openroad -exit /app/flow/flow.tcl > $O/flow.log 2>&1 || { echo "flow failed"; tail -5 $O/flow.log; exit 1; }
CHECK_ODB=$O/6_final.odb openroad -exit /app/flow/check.tcl > $O/check.log 2>&1
grep -h "Chip area" $O/synth_stat.txt
grep -E "ANT-0002|worst slack|^Total|placed cell" $O/check.log
sed -n '/max_slew\|max_capacitance/,+3p' $O/check.log | head
