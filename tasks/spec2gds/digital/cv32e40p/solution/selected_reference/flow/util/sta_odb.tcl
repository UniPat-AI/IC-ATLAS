# usage: ODB=... openroad -exit sta_odb.tcl
source /app/pdk/setup.tcl
edb_read_libs
read_db $::env(ODB)
read_sdc [expr {[info exists ::env(SDC)] ? $::env(SDC) : "/app/constraint.sdc"}]
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
estimate_parasitics -placement
report_checks -path_delay max -format full_clock_expanded -fields {fanout cap slew} -digits 3
report_worst_slack -max
report_tns
