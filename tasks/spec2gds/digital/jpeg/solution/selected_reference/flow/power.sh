#!/usr/bin/env bash
set -euo pipefail
export RESULT_DIR=${RESULT_DIR:-/app/out}
iverilog -g2012 -DFUNCTIONAL -DUNIT_DELAY='#0' -Ptestbench.HALF_PERIOD=3.5 -s testbench -o "$RESULT_DIR/power.vvp" "$RESULT_DIR/6_final.v" "$IC_ATLAS_GLSIM_LIB" /app/tb/testbench.v
vvp "$RESULT_DIR/power.vvp" +vcd "+vcd_file=$RESULT_DIR/activity.vcd" +vectors=/app/tb/power_vectors.txt > "$RESULT_DIR/power_sim.log"
/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad -exit /app/flow/activity_power.tcl > "$RESULT_DIR/power.log" 2>&1
