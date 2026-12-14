# Signoff-style self check on /app/out/6_final.odb (or $ODB):
# RCX extraction, STA with the sealed measurement SDC, power, DRV, antennas,
# and export of netlist/DEF/CDL for GL-sim, DRC and LVS.
source /app/pdk/setup.tcl
set ODB [expr {[info exists ::env(ODB)] ? $::env(ODB) : "/app/out/6_final.odb"}]
set CK  [expr {[info exists ::env(CKDIR)] ? $::env(CKDIR) : "/app/out/check"}]
file mkdir $CK
edb_read_libs
read_db $ODB
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]

write_verilog $CK/final.v
write_verilog -include_pwr_gnd $CK/final_pwr.v
write_def $CK/final.def
write_cdl -masters /app/pdk/cdl/sky130hd.cdl $CK/final.cdl

define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $::env(RCX_RULES)
write_spef $CK/final.spef
read_spef $CK/final.spef

set wns [sta::worst_slack -max]
set whs [sta::worst_slack -min]
puts [format "CHECK effCP_ns %.4f" [expr {25.9 - $wns}]]
puts [format "CHECK wns_ns %.4f whs_ns %.4f" $wns $whs]
report_checks -path_delay max -format full_clock_expanded -digits 3 > $CK/max_path.rpt
report_checks -path_delay min -format full_clock_expanded -digits 3 > $CK/min_path.rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators > $CK/drv.rpt
puts "CHECK drv_lines [llength [split [string trim [read [open $CK/drv.rpt]]] \n]]"
report_power > $CK/power.rpt
report_design_area
check_antennas -report_file $CK/antenna.rpt

# placed std-cell area excluding filler/tap/endcap/decap
set a 0.0
foreach inst [[ord::get_db_block] getInsts] {
  set m [$inst getMaster]
  set n [$m getName]
  if {[regexp {fill|tap|decap|endcap} $n]} continue
  set a [expr {$a + [$m getWidth] * [$m getHeight] / 1.0e6}]
}
puts [format "CHECK cell_area_um2 %.2f" $a]
