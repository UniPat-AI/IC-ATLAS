# Post-route metrics of an odb under the grading SDC: openroad -exit flow/measure.tcl
# (ODB env var, default /app/out/6_final.odb)
source /app/pdk/setup.tcl
edb_read_libs
read_db [expr {[info exists ::env(ODB)] ? $::env(ODB) : "/app/out/6_final.odb"}]
read_sdc [expr {[info exists ::env(SDC)] ? $::env(SDC) : "/etc/ic_atlas/measure.sdc"}]
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
extract_parasitics -ext_model_file $::env(RCX_RULES)
# RCX results reach STA only through SPEF
set spef /tmp/measure_[pid].spef
write_spef $spef
read_spef $spef
file delete $spef
set wns [sta::worst_slack -max]
puts [format "MEASURE wns %.3f effCP %.3f hold %.3f" $wns [expr {8.0 - $wns}] [sta::worst_slack -min]]
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_cell_usage
report_power
if {[info exists ::env(PATHS)]} { report_checks -path_delay max -format full_clock_expanded -digits 3 }
