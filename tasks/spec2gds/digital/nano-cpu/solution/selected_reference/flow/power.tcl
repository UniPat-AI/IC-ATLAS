source /app/pdk/setup.tcl
set out_dir /app/out
if {[info exists ::env(NANO_OUT)]} { set out_dir $::env(NANO_OUT) }
edb_read_libs
read_db $out_dir/6_final.odb
read_sdc /etc/ic_atlas/measure.sdc
source /app/pdk/setRC.tcl
set_propagated_clock [all_clocks]
set spef_file $out_dir/check.spef
if {[info exists ::env(NANO_SPEF)]} { set spef_file $::env(NANO_SPEF) }
read_spef $spef_file
read_vcd -scope activity_tb/dut $out_dir/activity.vcd
report_activity_annotation
report_power
