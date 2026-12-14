source /app/pdk/setup.tcl
edb_read_libs
read_db $::env(EDB_OUT_DIR)/4_cts.odb
read_sdc /etc/ic_atlas/measure.sdc
source /app/pdk/setRC.tcl
set_propagated_clock [all_clocks]
estimate_parasitics -placement
write_verilog $::env(EDB_OUT_DIR)/4_cts_sim.v
if {[info exists ::env(EDB_VCD)]} { read_vcd -scope tb/dut $::env(EDB_VCD) }
report_power
