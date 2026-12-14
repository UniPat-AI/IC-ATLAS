#!/bin/bash
# try_synth.sh <tag> [ABC ps]  -> /tmp/s_<tag>.v + STA summary
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
t=$1; d=${2:-6000}
SYNTH_OUT=/tmp/s_$t.v ABC_CLOCK_PS=$d yosys -q -c /app/flow/synth.tcl -l /tmp/synth_$t.log >/dev/null 2>&1 || { echo synth failed; tail /tmp/synth_$t.log; exit 1; }
grep "Chip area" /tmp/synth_$t.log | tail -1
NETLIST=/tmp/s_$t.v openroad -exit /app/flow/util/sta_net.tcl > /tmp/sta_$t.log 2>&1
grep -E "worst slack" /tmp/sta_$t.log; grep -A3 "^Startpoint" /tmp/sta_$t.log | head -2
