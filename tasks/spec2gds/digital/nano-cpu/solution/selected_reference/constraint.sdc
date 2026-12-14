current_design Nano_cpu

set clk_name  core_clock
set clk_port_name clk
set clk_period 5.3
set io_delay_ns 1.5

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [get_ports {run code[*] din[*] sin[*] io_i[*] int0 int1 int2}]
set_input_delay  $io_delay_ns -clock $clk_name $non_clock_inputs
set_output_delay $io_delay_ns -clock $clk_name [all_outputs]
set_false_path -from [get_ports reset]
