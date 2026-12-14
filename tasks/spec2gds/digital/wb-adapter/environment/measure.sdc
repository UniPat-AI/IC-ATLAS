# IC-Atlas fixed grading constraints.
# effcp_ns is the grading period minus setup WNS under these constraints.

create_clock -name core_clock -period 1.6 [get_ports clk]

# All required I/O port patterns must resolve.
set eb_in_ports  [get_ports {rst wbm_adr_i[*] wbm_dat_i[*] wbm_we_i wbm_sel_i[*] wbm_stb_i wbm_cyc_i wbs_dat_i[*] wbs_ack_i wbs_err_i wbs_rty_i}]
set eb_out_ports [get_ports {wbm_dat_o[*] wbm_ack_o wbm_err_o wbm_rty_o wbs_adr_o[*] wbs_dat_o[*] wbs_we_o wbs_sel_o[*] wbs_stb_o wbs_cyc_o}]
if {[llength $eb_in_ports] == 0 || [llength $eb_out_ports] == 0} {
  error "measure.sdc: I/O port pattern matched no port (in=[llength $eb_in_ports] out=[llength $eb_out_ports]) — refusing to measure with an unconstrained boundary"
}
set_input_delay  0.1 -clock core_clock $eb_in_ports
set_output_delay 0.1 -clock core_clock $eb_out_ports
