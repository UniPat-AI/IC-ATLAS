# quick STA of a synthesized netlist (no wires): openroad -exit sta_synth.tcl  (env NET, TOP)
source /app/pdk/setup.tcl
edb_read_lefs
edb_read_libs
read_verilog $::env(NET)
link_design $::env(TOP)
if {[info exists ::env(SDC)]} { read_sdc $::env(SDC) } else {
create_clock -name c -period 4 [get_ports clk]
set_input_delay 0.75 -clock c [delete_from_list [all_inputs] [get_ports clk]]
set_output_delay 0.75 -clock c [all_outputs]
}
set_load 0.01 [all_outputs]
report_checks -path_delay max -digits 3 -fields {cap slew fanout}
report_worst_slack -max
