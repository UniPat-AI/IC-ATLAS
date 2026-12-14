#!/bin/bash
# Self-check of a routed design: STA (grading SDC), GDS stream-out, DRC, LVS, GL sim.
#   /app/flow/selfcheck.sh [odb] [workdir]
ODB="${1:-/app/out/6_final.odb}"
W="${2:-/app/work/check}"
TOP=i2c_master_axil
mkdir -p "$W"
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1

cat > "$W/export.tcl" <<EOF
source /app/pdk/setup.tcl
edb_read_libs
read_db $ODB
write_def $W/final.def
write_verilog $W/final.v
write_cdl -masters /app/pdk/cdl/sky130hd.cdl $W/final.cdl
EOF
openroad -exit "$W/export.tcl" > "$W/export.log" 2>&1 || { echo "export failed"; exit 1; }

ODB="$ODB" openroad -exit /app/flow/sta_check.tcl > "$W/sta.log" 2>&1
grep "^CHK" "$W/sta.log"
python3 /app/flow/clkdepth.py "$W/final.v" | tail -1
grep -A12 "^max slew\|^max cap\|^max fanout\|Violations\|violations" "$W/sta.log" | head -20
grep -E "^Total|^Sequential|^Combinational|^Clock" "$W/sta.log" | head -6

klayout -zz -rd design=$TOP -rd in_def="$W/final.def" -rd out_file="$W/final.gds" \
  -r /app/flow/def2stream.py > "$W/stream.log" 2>&1
tail -1 "$W/stream.log"

(klayout -b -rd in_gds="$W/final.gds" -rd report_file="$W/drc.lyrdb" \
  -r /app/pdk/drc/sky130hd.lydrc > "$W/drc.log" 2>&1
 echo "DRC items: $(grep -c '<item>' "$W/drc.lyrdb")") &
# reference = the library subckts used by the design + the design netlist
grep -q "sky130_fd_sc_hd__conb_1" "$W/final.cdl" && echo "WARNING: design contains conb_1"
python3 /app/flow/mkref.py /app/pdk/cdl/sky130hd.cdl "$W/final.cdl" "$W/ref.cdl"
(klayout -b -rd in_gds="$W/final.gds" -rd cdl_file="$W/ref.cdl" -rd report_file="$W/lvs.lvsdb" \
  -rd target_netlist="$W/extracted.cir" -r /app/pdk/lvs/sky130hd.lylvs > "$W/lvs.log" 2>&1
 grep -E "Netlists match|don't match" "$W/lvs.log") &
(OUT_DIR="$W/glsim" /app/tb/run.sh gl "$W/final.v" > "$W/glsim.log" 2>&1; grep -E "^TEST|ERROR" "$W/glsim.log" | head -5) &
wait
