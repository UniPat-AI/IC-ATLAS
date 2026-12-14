source /app/pdk/setup.tcl
set out_dir $::env(EDB_OUT_DIR)
edb_read_libs
read_db $out_dir/6_final.odb
read_sdc /etc/ic_atlas/measure.sdc
source /app/pdk/setRC.tcl
set_propagated_clock [all_clocks]
read_spef $out_dir/6_final.spef
write_verilog $out_dir/6_final_sim.v
if {[info exists ::env(EDB_VCD)]} { read_vcd -scope tb/dut $::env(EDB_VCD) }
report_design_area
report_worst_slack -max
report_worst_slack -min
report_power
