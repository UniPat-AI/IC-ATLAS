#!/usr/bin/env bash
set -euo pipefail
cd /app
rm -f out/local_summary.txt out/validated_odb.sha256
OPENROAD_BIN=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
"$OPENROAD_BIN" -exit flow/export_odb.tcl > out/export_odb.log 2>&1
iverilog -g2012 -s tb -o out/rtl_sim tb/test.sv src/*.v "$IC_ATLAS_GLSIM_LIB"
vvp out/rtl_sim > out/rtl_sim.log
vvp out/rtl_sim +stress +seed=1776 > out/rtl_stress.log
iverilog -g2012 -DRTL_STATE_STRESS -s tb -o out/rtl_powerup_sim tb/test.sv src/*.v "$IC_ATLAS_GLSIM_LIB"
vvp out/rtl_powerup_sim +stress +seed=1776 > out/rtl_powerup.log
iverilog -g2012 -s tb_reset -o out/rtl_reset_sim tb/reset_interrupt.sv src/*.v "$IC_ATLAS_GLSIM_LIB"
vvp out/rtl_reset_sim > out/rtl_reset.log
iverilog -g2012 -s tb -o out/gate_sim tb/test.sv out/6_final.v "$IC_ATLAS_GLSIM_LIB"
vvp out/gate_sim +vcd > out/gate_sim.log
vvp out/gate_sim +stress +seed=1776 > out/gate_stress.log
iverilog -g2012 -s tb_reset -o out/gate_reset_sim tb/reset_interrupt.sv out/6_final.v "$IC_ATLAS_GLSIM_LIB"
vvp out/gate_reset_sim > out/gate_reset.log
"$OPENROAD_BIN" -exit flow/measure.tcl > out/measure.log 2>&1
klayout -b -r flow/export_gds.py > out/export.log 2>&1
python3 flow/prepare_lvs.py
klayout -b -rd in_gds=/app/out/6_final.gds -rd report_file=/app/out/drc.lyrdb -r pdk/drc/sky130hd.lydrc > out/drc.log 2>&1
klayout -b -rd in_gds=/app/out/6_final.gds -rd report_file=/app/out/lvs.lvsdb -rd cdl_file=/app/out/lvs_reference.cir -rd target_netlist=/app/out/extracted.cir -r out/check.lylvs > out/lvs.log 2>&1
python3 flow/check_reports.py | tee out/local_summary.txt
sha256sum out/6_final.odb > out/validated_odb.sha256
sha256sum src/*.v flow/*.tcl flow/*.py flow/*.sh constraint.sdc tb/*.sv > out/validated_sources.sha256
