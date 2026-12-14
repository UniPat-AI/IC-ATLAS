# IC-Atlas fixed grading constraints.
# effcp_ns is the grading period minus setup WNS under these constraints.

create_clock -name core_clock -period 30.0 [get_ports clk]

# All required I/O port patterns must resolve.
set eb_in_ports  [get_ports {run code[*] din[*] sin[*] io_i[*] int0 int1 int2}]
set eb_out_ports [get_ports {state[*] flags[*] code_add[*] data_add[*] dout[*] data_we stk_add[*] sout[*] stk_we io_add[*] io_o[*] io_we r_out[*]}]
if {[llength $eb_in_ports] == 0 || [llength $eb_out_ports] == 0} {
  error "measure.sdc: I/O port pattern matched no port (in=[llength $eb_in_ports] out=[llength $eb_out_ports]) — refusing to measure with an unconstrained boundary"
}
set_input_delay  1.5 -clock core_clock $eb_in_ports
set_output_delay 1.5 -clock core_clock $eb_out_ports

# Asynchronous reset is excluded from recovery/removal timing.
# The reset port must resolve before applying this exception.
set eb_async_reset_ports [get_ports {reset}]
if {[llength $eb_async_reset_ports] == 0} {
  error "measure.sdc: asynchronous-reset port pattern matched no port — refusing to measure, because a silently unmatched pattern restores the removal checks this declaration exists to exclude"
}
set_false_path -from $eb_async_reset_ports
