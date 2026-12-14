current_design serv_synth_wrapper
create_clock -name core_clock -period 2.7 [get_ports clk]
set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] [get_ports clk]]
set_input_delay 0.2 -clock core_clock $non_clock_inputs
set_output_delay 0.2 -clock core_clock [all_outputs]
