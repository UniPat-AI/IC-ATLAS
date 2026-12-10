create_clock -name clk -period 10 -waveform {0 5} [get_ports clk]
set_propagated_clock [all_clocks]
set_clock_transition 0.05 [all_clocks]
foreach p [all_inputs] {
 if {[get_full_name $p] ne "clk"} {
  set_input_delay 0 -clock clk -add_delay $p
  set_input_transition 0.05 $p
 }
}
foreach p [all_outputs] {
 set_output_delay 0 -clock clk -add_delay $p
 set_load 0.01 $p
}
