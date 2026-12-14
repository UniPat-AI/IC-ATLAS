#!/bin/bash
# /app/flow/check.sh [outdir] -- self signoff of a routed database:
#   ODB -> DEF/verilog/CDL (openroad), DEF+cell GDS -> GDS (klayout),
#   BEOL/offgrid DRC, LVS, gate-level sim of the netlist written from the ODB.
source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1
OUT=${1:-/app/out}
C=$OUT/check
mkdir -p $C
cd $C
P=/app/pdk

cat > export.tcl <<EOF
source /app/pdk/setup.tcl
edb_read_lefs
edb_read_libs
read_db $OUT/6_final.odb
write_def $C/final.def
write_verilog $C/final.v
write_cdl -masters $P/cdl/sky130hd.cdl $C/final.cdl
read_sdc /etc/ic_atlas/measure.sdc
source \$::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file \$::env(RCX_RULES)
# extraction alone does not annotate STA: without this every number below is wire-free
write_spef $C/final.spef
read_spef $C/final.spef
report_worst_slack -max -digits 3
report_worst_slack -min -digits 3
report_tns -digits 3
report_check_types -max_slew -max_capacitance -max_fanout -violators
check_antennas
puts "UNPLACED/UNROUTED:"
design_is_routed -verbose
set area 0.0
foreach inst [[ord::get_db_block] getInsts] {
  set m [\$inst getMaster]
  set n [\$m getName]
  if {[string match "*fill*" \$n] || [string match "*tapvpwrvgnd*" \$n] || [string match "*decap*" \$n]} continue
  set area [expr {\$area + [\$m getWidth]*[\$m getHeight]/1e6}]
}
puts "CELL AREA (no fill/tap/decap): \$area"
set_power_activity -input -activity 0.1
set_power_activity -input_port reset_n -activity 0
report_power
EOF
openroad -exit export.tcl > export.log 2>&1
grep -E "^worst slack|^tns|CELL AREA|violations|Total  " export.log
echo "DRV violators (slew/cap/fanout): $(grep -c VIOLATED export.log)"
grep -A3 "UNPLACED" export.log | tail -3

python3 /opt/ic_atlas/gds/generate_klayout_tech.py --template $P/sky130hd.lyt --output $C/tech.lyt \
  --lef-files $P/lef/sky130_fd_sc_hd.tlef $P/lef/sky130_fd_sc_hd_merged.lef >/dev/null
klayout -zz -rd tech_file=$C/tech.lyt -rd layer_map= -rd in_def=$C/final.def -rd design_name=montprod \
  -rd in_files=$P/gds/sky130_fd_sc_hd.gds -rd seal_file= -rd out_file=$C/final.gds \
  -r /opt/ic_atlas/gds/def2stream.py > gds.log 2>&1
grep -E "ERROR" gds.log | head
klayout -b -rd in_gds=$C/final.gds -rd report_file=$C/drc.lyrdb -r $P/drc/sky130hd.lydrc > drc.log 2>&1
echo "DRC violations: $(grep -c '<item>' drc.lyrdb)"
python3 /app/flow/mkcdl.py $C/final.cdl $P/cdl/sky130hd.cdl $C/lvs_ref.cdl
sed -i 's/^\(r[A-Za-z0-9]* [A-Za-z0-9]* [A-Za-z0-9]*\) short/\1 1m/' lvs_ref.cdl
klayout -b -rd in_gds=$C/final.gds -rd cdl_file=$C/lvs_ref.cdl -rd target_netlist=$C/extracted.cir -r $P/lvs/sky130hd.lylvs > lvs.log 2>&1
grep -iE "netlists match|don't match|do not match|mismatch" lvs.log | tail -3

iverilog -g2005 -DFUNCTIONAL -DUNIT_DELAY=#0 -o gl.vvp /app/tb/tb_montprod.v $C/final.v $IC_ATLAS_GLSIM_LIB > gl_compile.log 2>&1 || { echo "GL compile failed"; tail gl_compile.log; }
vvp -n gl.vvp +nrand=${NRAND:-2} > gl.log 2>&1
grep -E "^ops=|PASS|FAIL" gl.log
echo "assigns in final.v: $(grep -c '^ *assign' final.v)"
grep ERROR gl.log | head -5
