# power_vcd.tcl -- benchmark-activity power of a routed odb (CHK_ODB) from a
# gate-level VCD (CHK_VCD, scope tb_bench/dut) with extracted parasitics.
source /app/pdk/setup.tcl
read_db $::env(CHK_ODB)
edb_read_libs
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
set spef [file rootname $::env(CHK_ODB)].chk.spef
if { ![file exists $spef] } {
  extract_parasitics -ext_model_file $::env(RCX_RULES)
  write_spef $spef
}
read_spef $spef
read_vcd -scope tb_bench/dut $::env(CHK_VCD)
report_power
