# IC-Atlas fixed grading constraints.
# effcp_ns is the grading period minus setup WNS under these constraints.

create_clock -name core_clock -period 10.0 [get_ports clk]

# All required I/O port patterns must resolve.
set eb_in_ports  [get_ports {rst s_axil_awaddr[*] s_axil_awprot[*] s_axil_awvalid s_axil_wdata[*] s_axil_wstrb[*] s_axil_wvalid s_axil_bready s_axil_araddr[*] s_axil_arprot[*] s_axil_arvalid s_axil_rready i2c_scl_i i2c_sda_i}]
set eb_out_ports [get_ports {s_axil_awready s_axil_wready s_axil_bresp[*] s_axil_bvalid s_axil_arready s_axil_rdata[*] s_axil_rresp[*] s_axil_rvalid i2c_scl_o i2c_scl_t i2c_sda_o i2c_sda_t}]
if {[llength $eb_in_ports] == 0 || [llength $eb_out_ports] == 0} {
  error "measure.sdc: I/O port pattern matched no port (in=[llength $eb_in_ports] out=[llength $eb_out_ports]) — refusing to measure with an unconstrained boundary"
}
set_input_delay  0.5 -clock core_clock $eb_in_ports
set_output_delay 0.5 -clock core_clock $eb_out_ports
