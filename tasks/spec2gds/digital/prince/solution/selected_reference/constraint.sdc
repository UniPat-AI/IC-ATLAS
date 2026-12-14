current_design prince

set clk_name  core_clock
set clk_port_name clk
set clk_period 8.5
if {[info exists ::env(CLK_PERIOD)]} { set clk_period $::env(CLK_PERIOD) }
set io_delay_ns 1.0

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set_input_delay  $io_delay_ns -clock $clk_name $non_clock_inputs
set_output_delay $io_delay_ns -clock $clk_name [all_outputs]
# Asynchronous reset: not timed (matches the measurement constraints).
set_false_path -from [get_ports reset_n]
