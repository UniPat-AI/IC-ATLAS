#!/bin/bash
# run_grt.sh <tag> <srcdir> <period> [synth.tcl] : synth + P&R up to global route
# in /app/work/<tag> (env passes through: ADD_PS, HOLD_MARGIN, ICG_MAX, ...).
# Set FULL=1 to continue through detailed route.
tag=$1; src=$2; per=$3; syn=${4:-/app/flow/synth.tcl}
d=/app/work/$tag; rm -rf $d; mkdir -p $d; cp -r $src $d/src
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
cp $syn $d/synth.tcl
SRC_DIR=$d/src SYNTH_OUT=$d/1_synth.v yosys -q -c $d/synth.tcl -l $d/synth.log > /dev/null 2>&1 || { echo "$tag synth failed"; exit 1; }
sed "s#/app/flow/clkbuf.tcl#$d/clkbuf.tcl#" /app/flow/flow.tcl > $d/flow.tcl; cp /app/flow/clkbuf.tcl $d/
STOP=1; [ "$FULL" = 1 ] && STOP=0
OUT=$d NETLIST=$d/1_synth.v CLK_PERIOD=$per STOP_AFTER_GRT=$STOP HOLD_MARGIN=${HOLD_MARGIN:-0.15} ICG_MAX=${ICG_MAX:-64} \
  ANT_MARGIN=${ANT_MARGIN:-50} THREADS=${THREADS:-8} openroad -exit $d/flow.tcl > $d/flow.log 2>&1
echo "$tag @$per synth $(grep 'Chip area' $d/synth.log | tail -1 | awk '{print $NF}') $(grep '^worst slack' $d/flow.log | head -2 | awk '{print $NF}' | tr '\n' ' ') $(grep 'Design area' $d/flow.log | head -1)"
