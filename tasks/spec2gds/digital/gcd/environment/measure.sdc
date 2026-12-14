# IC-Atlas fixed grading constraints.
# effcp_ns is the grading period minus setup WNS under these constraints.

create_clock -name core_clock -period 1.1 [get_ports clk]

# All required I/O port patterns must resolve.
set eb_in_ports  [get_ports {reset req_msg[*] req_val resp_rdy}]
set eb_out_ports [get_ports {req_rdy resp_msg[*] resp_val}]
if {[llength $eb_in_ports] == 0 || [llength $eb_out_ports] == 0} {
  error "measure.sdc: I/O port pattern matched no port (in=[llength $eb_in_ports] out=[llength $eb_out_ports]) — refusing to measure with an unconstrained boundary"
}
set_input_delay  0.22 -clock core_clock $eb_in_ports
set_output_delay 0.22 -clock core_clock $eb_out_ports
