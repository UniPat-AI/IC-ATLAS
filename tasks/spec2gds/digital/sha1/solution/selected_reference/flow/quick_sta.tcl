# Quick pre-layout STA of a synthesized netlist (no wires, DRV-repaired):
#   CHK_NET=<netlist> openroad -exit quick_sta.tcl
source /app/pdk/setup.tcl
edb_read_lefs
edb_read_libs
read_verilog $::env(CHK_NET)
link_design sha1
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)
initialize_floorplan -utilization 50 -aspect_ratio 1 -core_space 2 -site unithd
remove_buffers
repair_design
set a 0.0
foreach inst [[ord::get_db_block] getInsts] { set m [$inst getMaster]; set a [expr {$a + [$m getWidth]*[$m getHeight]/1e6}] }
puts [format "QSTA area=%.1f wns=%.3f effCP=%.3f" $a [sta::worst_slack -max] [expr {8.0-[sta::worst_slack -max]}]]
report_checks -from [all_inputs] -to [all_outputs] -format end
report_checks -from [all_inputs] -to [all_registers -data_pins] -format end
report_checks -from [all_registers -clock_pins] -to [all_outputs] -format end
report_checks -from [all_registers -clock_pins] -to [all_registers -data_pins] -digits 3
