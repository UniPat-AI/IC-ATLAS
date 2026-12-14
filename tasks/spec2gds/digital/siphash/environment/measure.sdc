# IC-Atlas fixed grading constraints.
# effcp_ns is the grading period minus setup WNS under these constraints.

create_clock -name core_clock -period 25.9 [get_ports clk]

# All required I/O port patterns must resolve.
set eb_in_ports  [get_ports {reset_n cs we addr[*] write_data[*]}]
set eb_out_ports [get_ports {read_data[*]}]
if {[llength $eb_in_ports] == 0 || [llength $eb_out_ports] == 0} {
  error "measure.sdc: I/O port pattern matched no port (in=[llength $eb_in_ports] out=[llength $eb_out_ports]) — refusing to measure with an unconstrained boundary"
}
set_input_delay  1.3 -clock core_clock $eb_in_ports
set_output_delay 1.3 -clock core_clock $eb_out_ports
