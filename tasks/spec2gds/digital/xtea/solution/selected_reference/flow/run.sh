#!/bin/bash
# /app/flow/run.sh -- full reproduction: synthesis, place & route, self-checks.
# Usage: /app/flow/run.sh [outdir]   (env knobs of synth.tcl / flow.tcl apply)
# Steps can be skipped with SKIP_SYN=1, SKIP_PNR=1, SKIP_SIGNOFF=1.
set -e
OUT=${1:-/app/out}
mkdir -p $OUT
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1 || true
export SYN_OUT=$OUT/xtea_synth.v FLOW_NETLIST=$OUT/xtea_synth.v FLOW_OUT=$OUT
if [ -z "$SKIP_SYN" ]; then
  yosys -c /app/flow/synth.tcl > $OUT/synth.log 2>&1
  grep "Chip area" $OUT/xtea_synth.stat
fi
if [ -z "$SKIP_PNR" ]; then
  # run a snapshot: OpenROAD reads the script incrementally
  cp /app/flow/flow.tcl $OUT/flow_run.tcl
  openroad -exit $OUT/flow_run.tcl > $OUT/flow.log 2>&1
fi
ODB=$OUT/6_final.odb openroad -exit /app/flow/check.tcl > $OUT/check.log 2>&1
grep "^CHECK\|Total  \|violations\|Found" $OUT/check.log
cd /app/tb
iverilog -g2012 -DFUNCTIONAL -DUNIT_DELAY=#0 -o $OUT/gl.vvp tb.v $OUT/6_final.v \
  /opt/pdk/sky130hd/verilog/sky130_fd_sc_hd_glsim.v
vvp -n $OUT/gl.vvp > $OUT/gl.log 2>&1
tail -2 $OUT/gl.log
if [ -z "$SKIP_SIGNOFF" ]; then
  /app/flow/signoff.sh $OUT/6_final.odb $OUT/signoff
fi
