#!/usr/bin/env bash
set -euo pipefail
export NANO_OUT=${NANO_OUT:-/app/out}
openroad_bin=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
"$openroad_bin" -exit /app/flow/check.tcl > "$NANO_OUT/check.log" 2>&1
bash /app/tb/run.sh "$NANO_OUT/check.v" "$(basename "$(dirname "$NANO_OUT")")_routed" > "$NANO_OUT/simulation.log" 2>&1
iverilog -g2012 -s activity_tb -o "$NANO_OUT/activity_sim" "$NANO_OUT/check.v" "${IC_ATLAS_GLSIM_LIB:-/opt/pdk/sky130hd/verilog/sky130_fd_sc_hd_glsim.v}" /app/tb/activity_tb.v
vvp "$NANO_OUT/activity_sim" "+vcd=$NANO_OUT/activity.vcd" > "$NANO_OUT/activity.log" 2>&1
"$openroad_bin" -exit /app/flow/power.tcl > "$NANO_OUT/power.log" 2>&1
klayout -b -r /app/flow/gds.py > "$NANO_OUT/gds.log" 2>&1
"$openroad_bin" -python -exit /app/flow/metal_manifest.py > "$NANO_OUT/metal_manifest.log" 2>&1
klayout -b -r /app/flow/metal_check.py > "$NANO_OUT/metal_check.log" 2>&1
klayout -b -rd "in_gds=$NANO_OUT/6_final.gds" -rd "report_file=$NANO_OUT/drc.rdb" -r /app/pdk/drc/sky130hd.lydrc > "$NANO_OUT/drc.log" 2>&1
klayout -b -r /app/flow/drc_report.py > "$NANO_OUT/drc_summary.log" 2>&1
python3 /app/flow/prepare_lvs.py > "$NANO_OUT/lvs_prepare.log" 2>&1
klayout -b -rd "in_gds=$NANO_OUT/6_final.gds" -rd "cdl_file=$NANO_OUT/6_lvs.cdl" -rd "report_file=$NANO_OUT/device.lvsdb" -rd "target_netlist=$NANO_OUT/extracted.cir" -r "$NANO_OUT/device_check.lylvs" > "$NANO_OUT/lvs.log" 2>&1
klayout -b -r /app/flow/lvs_report.py > "$NANO_OUT/lvs_summary.log" 2>&1
klayout -b -r /app/flow/lvs_ports.py > "$NANO_OUT/port_lvs.log" 2>&1
sha256sum "$NANO_OUT/6_final.odb" > "$NANO_OUT/checked_odb.sha256"
python3 /app/flow/summarize.py > "$NANO_OUT/summary.log"
printf 'All local checks passed for %s/6_final.odb\n' "$NANO_OUT"
