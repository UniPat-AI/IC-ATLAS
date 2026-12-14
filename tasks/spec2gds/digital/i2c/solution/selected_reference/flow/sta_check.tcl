# Self-check of a routed database against the grading constraints.
# ODB=/app/out/6_final.odb openroad -exit /app/flow/sta_check.tcl
source /app/pdk/setup.tcl
set odb [expr {[info exists ::env(ODB)] ? $::env(ODB) : "/app/out/6_final.odb"}]
edb_read_libs
read_db $odb
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $::env(RCX_RULES)
set_propagated_clock [all_clocks]

set die [ord::get_die_area]
puts "CHK die_area [expr {([lindex $die 2]-[lindex $die 0])*([lindex $die 3]-[lindex $die 1])}]"
puts "CHK wns [sta::worst_slack -max]"
puts "CHK effCP [expr {10.0 - min(0.0, [sta::worst_slack -max]) - (([sta::worst_slack -max] > 0) ? [sta::worst_slack -max] : 0)}]"
puts "CHK hold_ws [sta::worst_slack -min]"
report_checks -path_delay max -format full_clock_expanded -digits 3
report_checks -path_delay min -digits 3
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_power
report_clock_skew
check_antennas
