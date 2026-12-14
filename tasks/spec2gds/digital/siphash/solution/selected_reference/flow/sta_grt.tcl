source /app/pdk/setup.tcl
edb_read_libs
read_db [expr {[info exists ::env(ODB)] ? $::env(ODB) : "/app/out/5_1_grt.odb"}]
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
estimate_parasitics -global_routing
report_checks -path_delay max -group_path_count 3 -format full_clock_expanded -fields {fanout cap slew} -digits 3
report_worst_slack -max
report_worst_slack -min
