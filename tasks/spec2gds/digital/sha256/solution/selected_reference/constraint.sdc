current_design sha256

set clk_name  core_clock
set clk_port_name clk
set clk_period 11.6
set io_delay_ns 5.18

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set_input_delay  $io_delay_ns -clock $clk_name $non_clock_inputs
set_output_delay $io_delay_ns -clock $clk_name [all_outputs]
# asynchronous reset: no recovery/removal timing (as in the measurement SDC)
set_false_path -from [get_ports reset_n]
