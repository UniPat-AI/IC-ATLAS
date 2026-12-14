# IC-Atlas fixed grading constraints.
# effcp_ns is the grading period minus setup WNS under these constraints.

create_clock -name core_clock -period 15.0 [get_ports clk]

# All required I/O port patterns must resolve.
set eb_in_ports  [get_ports {ui_in[*] uio_in[*] ena rst_n}]
set eb_out_ports [get_ports {uo_out[*] uio_out[*] uio_oe[*]}]
if {[llength $eb_in_ports] == 0 || [llength $eb_out_ports] == 0} {
  error "measure.sdc: I/O port pattern matched no port (in=[llength $eb_in_ports] out=[llength $eb_out_ports]) — refusing to measure with an unconstrained boundary"
}
set_input_delay  0.75 -clock core_clock $eb_in_ports
set_output_delay 0.75 -clock core_clock $eb_out_ports
