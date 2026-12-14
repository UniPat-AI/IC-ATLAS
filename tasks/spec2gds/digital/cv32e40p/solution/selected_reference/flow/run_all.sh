#!/bin/bash
# full build: synth + P&R; logs in /app/out
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
cd /app/out
yosys -q -c /app/flow/synth.tcl -l /app/out/synth.log > /dev/null || exit 1
grep "Chip area" /app/out/synth.log | tail -1
openroad -exit /app/flow/flow.tcl > /app/out/flow.log 2>&1
grep -E "^====|ERROR" /app/out/flow.log | tail -3
