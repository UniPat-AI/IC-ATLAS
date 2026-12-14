# /app/flow/measure.tcl -- self-check of a routed database with the sealed
# measurement constraints: RCX extraction, STA (setup/hold/DRV), area, power.
# Run: openroad -exit /app/flow/measure.tcl   (MEAS_ODB overrides the database)
source /app/pdk/setup.tcl
set odb [expr {[info exists ::env(MEAS_ODB)] ? $::env(MEAS_ODB) : "/app/out/6_final.odb"}]
set sdc [expr {[info exists ::env(MEAS_SDC)] ? $::env(MEAS_SDC) : "/etc/ic_atlas/measure.sdc"}]
edb_read_libs
read_db $odb
read_sdc $sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $::env(RCX_RULES)
write_spef /tmp/meas.spef
read_spef /tmp/meas.spef

report_checks -path_delay max -group_path_count 3 -format full_clock_expanded -fields {slew cap fanout}
report_checks -path_delay min -group_path_count 1
set wns [sta::worst_slack -max]
set whs [sta::worst_slack -min]
puts "MEAS wns_max [format %.4f $wns] effCP [format %.4f [expr {2.0 - $wns}]] worst_hold [format %.4f $whs]"
unset_propagated_clock [all_clocks]
puts "MEAS ideal_effCP [format %.4f [expr {2.0 - [sta::worst_slack -max]}]] ideal_hold [format %.4f [sta::worst_slack -min]]"
set_propagated_clock [all_clocks]
report_check_types -max_slew -max_capacitance -max_fanout -violators
puts "MEAS slew_viol [sta::max_slew_violation_count] cap_viol [sta::max_capacitance_violation_count] fanout_viol [sta::max_fanout_violation_count]"

# area of placed std cells, excluding fill / tap / decap / endcap
set area 0.0
set n 0
foreach inst [[ord::get_db_block] getInsts] {
  set m [$inst getMaster]
  set name [$m getName]
  if {[regexp {fill|tapvpwrvgnd|decap|endcap|phy} $name]} continue
  set area [expr {$area + [$m getWidth] * [$m getHeight] / 1e6}]
  incr n
}
puts "MEAS cell_area [format %.3f $area] cells $n"
report_power
if {[info exists ::env(MEAS_VCD)]} {
  read_vcd -scope $::env(MEAS_VCD_SCOPE) $::env(MEAS_VCD)
  report_power
}
