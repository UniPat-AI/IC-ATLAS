# IC-Atlas fixed grading constraints.
# effcp_ns is the grading period minus setup WNS under these constraints.

create_clock -name core_clock -period 2.0 [get_ports clk]

# All required I/O port patterns must resolve.
set eb_in_ports  [get_ports {rst s_axis_tdata[*] s_axis_tkeep[*] s_axis_tvalid[*] s_axis_tlast[*] s_axis_tid[*] s_axis_tdest[*] s_axis_tuser[*] m_axis_tready}]
set eb_out_ports [get_ports {s_axis_tready[*] m_axis_tdata[*] m_axis_tkeep[*] m_axis_tvalid m_axis_tlast m_axis_tid[*] m_axis_tdest[*] m_axis_tuser[*]}]
if {[llength $eb_in_ports] == 0 || [llength $eb_out_ports] == 0} {
  error "measure.sdc: I/O port pattern matched no port (in=[llength $eb_in_ports] out=[llength $eb_out_ports]) — refusing to measure with an unconstrained boundary"
}
set_input_delay  0.1 -clock core_clock $eb_in_ports
set_output_delay 0.1 -clock core_clock $eb_out_ports
