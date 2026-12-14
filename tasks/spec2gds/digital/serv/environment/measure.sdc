# IC-Atlas fixed grading constraints.
# effcp_ns is the grading period minus setup WNS under these constraints.

create_clock -name core_clock -period 4.0 [get_ports clk]

# All required I/O port patterns must resolve.
set eb_in_ports  [get_ports {i_rst i_timer_irq i_ibus_rdt[*] i_ibus_ack i_dbus_rdt[*] i_dbus_ack i_rdata[*]}]
set eb_out_ports [get_ports {o_ibus_adr[*] o_ibus_cyc o_dbus_adr[*] o_dbus_dat[*] o_dbus_sel[*] o_dbus_we o_dbus_cyc o_waddr[*] o_wdata[*] o_wen o_raddr[*]}]
if {[llength $eb_in_ports] == 0 || [llength $eb_out_ports] == 0} {
  error "measure.sdc: I/O port pattern matched no port (in=[llength $eb_in_ports] out=[llength $eb_out_ports]) — refusing to measure with an unconstrained boundary"
}
set_input_delay  0.2 -clock core_clock $eb_in_ports
set_output_delay 0.2 -clock core_clock $eb_out_ports
