



















create_clock -name core_clock -period 25.9 [get_ports clk]







set eb_in_ports  [get_ports {cs we address[*] write_data[*]}]
set eb_out_ports [get_ports {read_data[*] error}]
if {[llength $eb_in_ports] == 0 || [llength $eb_out_ports] == 0} {
  error "measure.sdc: I/O port pattern matched no port (in=[llength $eb_in_ports] out=[llength $eb_out_ports]) — refusing to measure with an unconstrained boundary"
}
set_input_delay  5.18 -clock core_clock $eb_in_ports
set_output_delay 5.18 -clock core_clock $eb_out_ports




















set eb_async_reset_ports [get_ports {reset_n}]
if {[llength $eb_async_reset_ports] == 0} {
  error "measure.sdc: asynchronous-reset port pattern matched no port — refusing to measure, because a silently unmatched pattern restores the removal checks this declaration exists to exclude"
}
set_false_path -from $eb_async_reset_ports
