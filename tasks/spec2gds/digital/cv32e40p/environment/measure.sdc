# IC-Atlas fixed grading constraints.
# effcp_ns is the grading period minus setup WNS under these constraints.

create_clock -name core_clock -period 12.0 [get_ports clk_i]

# All required I/O port patterns must resolve.
set eb_in_ports  [get_ports {pulp_clock_en_i scan_cg_en_i boot_addr_i[*] mtvec_addr_i[*] dm_halt_addr_i[*] hart_id_i[*] dm_exception_addr_i[*] instr_gnt_i instr_rvalid_i instr_rdata_i[*] data_gnt_i data_rvalid_i data_rdata_i[*] irq_i[*] debug_req_i fetch_enable_i}]
set eb_out_ports [get_ports {instr_req_o instr_addr_o[*] data_req_o data_we_o data_be_o[*] data_addr_o[*] data_wdata_o[*] irq_ack_o irq_id_o[*] debug_havereset_o debug_running_o debug_halted_o core_sleep_o}]
if {[llength $eb_in_ports] == 0 || [llength $eb_out_ports] == 0} {
  error "measure.sdc: I/O port pattern matched no port (in=[llength $eb_in_ports] out=[llength $eb_out_ports]) — refusing to measure with an unconstrained boundary"
}
set_input_delay  0.6 -clock core_clock $eb_in_ports
set_output_delay 0.6 -clock core_clock $eb_out_ports

# Asynchronous reset is excluded from recovery/removal timing.
# The reset port must resolve before applying this exception.
set eb_async_reset_ports [get_ports {rst_ni}]
if {[llength $eb_async_reset_ports] == 0} {
  error "measure.sdc: asynchronous-reset port pattern matched no port — refusing to measure, because a silently unmatched pattern restores the removal checks this declaration exists to exclude"
}
set_false_path -from $eb_async_reset_ports
