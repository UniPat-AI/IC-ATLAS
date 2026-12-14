source /app/pdk/setup.tcl
set result /app/out
if {[info exists ::env(RESULT_DIR)]} { set result $::env(RESULT_DIR) }
edb_read_lefs
edb_read_libs
read_db $result/6_final.odb
read_sdc /etc/ic_atlas/measure.sdc
read_spef $result/6_final.spef
set_propagated_clock [all_clocks]
read_vcd -scope testbench/dut $result/activity.vcd
report_activity_annotation
report_power -digits 6
