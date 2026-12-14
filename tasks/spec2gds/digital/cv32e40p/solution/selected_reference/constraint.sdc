current_design cv32e40p_top

set clk_name      core_clock
set clk_port_name clk_i
if {[info exists ::env(CLK_PERIOD)]} { set clk_period $::env(CLK_PERIOD) } else { set clk_period 4.5 }
set clk_io_delay  0.6

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set_input_delay  $clk_io_delay -clock $clk_name $non_clock_inputs
set_output_delay $clk_io_delay -clock $clk_name [all_outputs]
set_false_path -from [get_ports rst_ni]
