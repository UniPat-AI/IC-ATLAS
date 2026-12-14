# /app/flow/finish.tcl -- post-route stage of flow.tcl: fill and final
# export of $FLOW_OUT/5_route.odb (run by flow.tcl after antenna repair).
source /app/pdk/setup.tcl

proc envd {name def} { expr {[info exists ::env($name)] ? $::env($name) : $def} }
set out [envd FLOW_OUT /app/out]
set_thread_count [envd FLOW_THREADS 4]

edb_read_libs
read_db $out/5_route.odb
read_sdc /app/constraint.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]

filler_placement $::env(FILL_CELLS)
global_connect
check_placement

check_antennas -report_file $out/antenna.rpt
estimate_parasitics -global_routing
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_tns
report_wns
report_worst_slack -min
report_design_area

write_db $out/6_final.odb
write_def $out/6_final.def
write_verilog $out/6_final.v
