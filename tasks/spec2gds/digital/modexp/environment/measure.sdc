# IC-Atlas fixed grading constraints.
# effcp_ns is the grading period minus setup WNS under these constraints.

create_clock -name core_clock -period 4.0 [get_ports clk]

# All required I/O port patterns must resolve.
set eb_in_ports  [get_ports {calculate length[*] opa_data[*] opb_data[*] opm_data[*]}]
set eb_out_ports [get_ports {ready opa_addr[*] opb_addr[*] opm_addr[*] result_addr[*] result_data[*] result_we}]
if {[llength $eb_in_ports] == 0 || [llength $eb_out_ports] == 0} {
  error "measure.sdc: I/O port pattern matched no port (in=[llength $eb_in_ports] out=[llength $eb_out_ports]) — refusing to measure with an unconstrained boundary"
}
set_input_delay  0.75 -clock core_clock $eb_in_ports
set_output_delay 0.75 -clock core_clock $eb_out_ports

# Asynchronous reset is excluded from recovery/removal timing.
# The reset port must resolve before applying this exception.
set eb_async_reset_ports [get_ports {reset_n}]
if {[llength $eb_async_reset_ports] == 0} {
  error "measure.sdc: asynchronous-reset port pattern matched no port — refusing to measure, because a silently unmatched pattern restores the removal checks this declaration exists to exclude"
}
set_false_path -from $eb_async_reset_ports
