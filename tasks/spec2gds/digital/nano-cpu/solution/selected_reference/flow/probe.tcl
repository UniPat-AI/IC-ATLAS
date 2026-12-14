source /app/pdk/setup.tcl
set_thread_count 2
edb_read_libs
read_db $::env(NANO_OUT)/5_global.odb
read_sdc /etc/ic_atlas/measure.sdc
source /app/pdk/setRC.tcl
set_propagated_clock [all_clocks]
estimate_parasitics -placement
if {[info exists ::env(NANO_VCD)]} {
    read_vcd -scope activity_tb/dut $::env(NANO_VCD)
    report_activity_annotation
}
report_checks -path_delay max -format full_clock_expanded -group_path_count 3
report_worst_slack -min
report_design_area
report_power
puts "VIOLATION_APIS [info commands sta::*violation*]"
puts "RAW_SLACK [sta::worst_slack -max] [sta::worst_slack -min]"
