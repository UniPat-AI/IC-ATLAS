current_design ocs_audio

set clk_name  core_clock
set clk_port_name CLK_I
set clk_period 4.2
set io_delay_ns 1.8

set clk_port [get_ports $clk_port_name]
create_clock -name $clk_name -period $clk_period $clk_port

set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
set_input_delay  $io_delay_ns -clock $clk_name $non_clock_inputs
set_output_delay $io_delay_ns -clock $clk_name [all_outputs]
set_false_path -from [get_ports reset_n]
