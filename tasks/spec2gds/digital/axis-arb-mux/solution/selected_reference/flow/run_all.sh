#!/bin/bash
# Rebuild /app/out/6_final.odb from /app/src and run the full self-check:
# synthesis, place & route, sealed-SDC measurement, gate-level sim, DRC + LVS.
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
cd /app
yosys -q -c flow/synth.tcl > out/synth.log 2>&1 || { echo "synthesis failed, see out/synth.log"; exit 1; }
openroad -exit flow/flow.tcl > out/flow.log 2>&1
tail -1 out/flow.log
openroad -exit flow/measure.tcl 2>&1 | grep -E "^MEAS|^Total "
tb/run_gl.sh | grep -E "PASS|FAIL|ERROR|hist"
flow/signoff/signoff.sh
grep -E "ANT-000[12]" out/flow.log | tail -2
