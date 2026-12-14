#!/usr/bin/env bash
set -euo pipefail
export RESULT_DIR=${RESULT_DIR:-/app/out}
/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad -exit /app/flow/verify_odb.tcl > "$RESULT_DIR/verify_odb.log" 2>&1
/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad -exit /app/flow/export_odb.tcl > "$RESULT_DIR/export_odb.log" 2>&1
iverilog -g2012 -DFUNCTIONAL -DUNIT_DELAY='#0' -s testbench -o "$RESULT_DIR/gates.vvp" "$RESULT_DIR/6_final.v" "$IC_ATLAS_GLSIM_LIB" /app/tb/testbench.v
stdbuf -oL vvp "$RESULT_DIR/gates.vvp" > "$RESULT_DIR/gates.log"
klayout -b -r /app/flow/export_gds.py > "$RESULT_DIR/export_gds.log" 2>&1
klayout -b -rd "in_gds=$RESULT_DIR/6_final.gds" -rd "report_file=$RESULT_DIR/drc.lyrdb" -r /app/pdk/drc/sky130hd.lydrc > "$RESULT_DIR/drc.log" 2>&1
klayout -b -r /app/flow/prepare_lvs.py > "$RESULT_DIR/prepare_lvs.log" 2>&1
cd "$RESULT_DIR"
klayout -b -rd "in_gds=$RESULT_DIR/6_final.gds" -rd "cdl_file=$RESULT_DIR/lvs_reference.cdl" -rd "target_netlist=$RESULT_DIR/extracted.cir" -r /app/pdk/lvs/sky130hd.lylvs > "$RESULT_DIR/lvs.log" 2>&1
/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad -exit -python /app/flow/dump_terminals.py > "$RESULT_DIR/terminals.log" 2>&1
klayout -b -r /app/flow/check_continuity.py > "$RESULT_DIR/continuity.log" 2>&1
python3 /app/flow/check_reports.py
