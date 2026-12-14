# power_inst.tcl -- per-instance VCD power (CHK_ODB, CHK_VCD) for breakdowns
source /app/pdk/setup.tcl
read_db $::env(CHK_ODB)
edb_read_libs
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
read_spef [file rootname $::env(CHK_ODB)].chk.spef
read_vcd -scope tb_bench/dut $::env(CHK_VCD)
report_power -instances [get_cells *] -digits 6
