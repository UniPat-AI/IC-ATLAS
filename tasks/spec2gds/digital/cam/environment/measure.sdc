# IC-Atlas fixed grading constraints.
# effcp_ns is the grading period minus setup WNS under these constraints.

create_clock -name core_clock -period 5.0 [get_ports clk]

# All required I/O port patterns must resolve.
set eb_in_ports  [get_ports {rst write_addr[*] write_data[*] write_delete write_enable compare_data[*]}]
set eb_out_ports [get_ports {write_busy match_many[*] match_single[*] match_addr[*] match}]
if {[llength $eb_in_ports] == 0 || [llength $eb_out_ports] == 0} {
  error "measure.sdc: I/O port pattern matched no port (in=[llength $eb_in_ports] out=[llength $eb_out_ports]) — refusing to measure with an unconstrained boundary"
}
set_input_delay  1.0 -clock core_clock $eb_in_ports
set_output_delay 1.0 -clock core_clock $eb_out_ports
