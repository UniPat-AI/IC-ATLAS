# /app/flow/check.tcl -- self-check of a routed ODB under the measurement SDC.
# Run: openroad -exit /app/flow/check.tcl   (CHECK_ODB overrides the DB path)
source /app/pdk/setup.tcl
set odb [expr {[info exists ::env(CHECK_ODB)] ? $::env(CHECK_ODB) : "/app/out/6_final.odb"}]
edb_read_libs
read_db $odb
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
extract_parasitics -ext_model_file $::env(RCX_RULES)
puts "== route/place"
check_placement
check_antennas
puts "== timing (T=9.0)"
report_wns
report_tns
report_worst_slack -max
report_worst_slack -min
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_checks -path_delay max -group_path_count 3 -format end
report_checks -path_delay max -fields {slew cap fanout} -digits 3
report_checks -path_delay min -digits 3
report_power
report_design_area
set a 0
foreach inst [[ord::get_db_block] getInsts] {
  set m [$inst getMaster]
  if {[$m getType] eq "CORE_SPACER" || [string match "*tapvpwrvgnd*" [$m getName]] || [string match "*fill*" [$m getName]]} continue
  set a [expr {$a + [$m getWidth] * [$m getHeight] / 1.0e6}]
}
puts [format "placed cell area (excl fill/tap) = %.2f um^2" $a]
