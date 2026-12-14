# quick unplaced STA of a synthesized netlist: NETLIST=... openroad -exit sta_net.tcl
source /app/pdk/setup.tcl
edb_read_libs
read_lef $::env(TECH_LEF); read_lef $::env(SC_LEF)
read_verilog $::env(NETLIST)
link_design cv32e40p_top
read_sdc /app/constraint.sdc
set_load 0.01 [all_outputs]
set_dont_use $::env(DONT_USE_CELLS)
repair_design -pre_placement
if {[info exists ::env(PATHS)]} { report_checks -path_delay max -group_path_count $::env(PATHS) -format end } 
report_checks -path_delay max -fields {fanout cap} -digits 3
report_worst_slack -max
report_design_area
