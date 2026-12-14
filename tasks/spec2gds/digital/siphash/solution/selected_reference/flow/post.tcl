# Post-route electrical repair on extracted (RCX) parasitics; run in a fresh
# process between the two detailed-route passes. Reads $IN, writes $OUT.
source /app/pdk/setup.tcl
source /app/flow/common.tcl
set_thread_count [expr {[info exists ::env(FLOW_THREADS)] ? $::env(FLOW_THREADS) : 8}]
edb_read_libs
read_db $::env(IN)
read_sdc /app/constraint.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)
set_propagated_clock [all_clocks]
remove_fillers
global_connect
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $::env(RCX_RULES)
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_worst_slack -max
report_worst_slack -min
repair_design -slew_margin 10 -cap_margin 10
repair_timing -hold -hold_margin 0.05
detailed_placement
check_placement -verbose
global_connect
report_check_types -max_slew -max_capacitance -max_fanout -violators
write_db $::env(OUT)
