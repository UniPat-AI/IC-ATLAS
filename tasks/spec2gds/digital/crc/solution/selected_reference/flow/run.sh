#!/bin/bash
# Synthesize + place-and-route lfsr_crc into a run directory.
# usage: run.sh <run_dir> [KNOB=value ...]   (knobs documented in synth.tcl / flow.tcl)
set -e
source /app/tb/env.sh 2>/dev/null || export PATH=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin:/OpenROAD-flow-scripts/tools/install/yosys/bin:$PATH
RD=$1; shift
mkdir -p $RD
for kv in "$@"; do export "$kv"; done
export SYNTH_OUT=$RD/1_synth.v NETLIST=$RD/1_synth.v OUT_DIR=$RD
cd $RD
yosys -q -l $RD/synth.log -c /app/flow/synth.tcl > /dev/null
timeout ${FLOW_TIMEOUT:-900} openroad -exit /app/flow/flow.tcl > $RD/flow.log 2>&1
grep -E "^FLOW|Design area" $RD/flow.log
