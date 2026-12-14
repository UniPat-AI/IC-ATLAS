# IC-Atlas fixed grading constraints.
# effcp_ns is the grading period minus setup WNS under these constraints.

create_clock -name core_clock -period 4.5 [get_ports clk]

# All required I/O port patterns must resolve.
set eb_in_ports  [get_ports {rst input_phase_tdata[*] input_phase_tvalid input_phase_step_tdata[*] input_phase_step_tvalid output_sample_tready}]
set eb_out_ports [get_ports {input_phase_tready input_phase_step_tready output_sample_i_tdata[*] output_sample_q_tdata[*] output_sample_tvalid}]
if {[llength $eb_in_ports] == 0 || [llength $eb_out_ports] == 0} {
  error "measure.sdc: I/O port pattern matched no port (in=[llength $eb_in_ports] out=[llength $eb_out_ports]) — refusing to measure with an unconstrained boundary"
}
set_input_delay  0.9 -clock core_clock $eb_in_ports
set_output_delay 0.9 -clock core_clock $eb_out_ports
