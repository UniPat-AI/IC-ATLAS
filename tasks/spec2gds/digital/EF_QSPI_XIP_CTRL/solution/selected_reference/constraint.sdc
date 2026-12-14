current_design EF_QSPI_XIP_CTRL

set clk_name  core_clock
set clk_port_name clk
set clk_period 0.99
set io_delay_ns 0.14

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set_input_delay  $io_delay_ns -clock $clk_name $non_clock_inputs
set_output_delay $io_delay_ns -clock $clk_name [all_outputs]
set_false_path -from [get_ports rst_n]
