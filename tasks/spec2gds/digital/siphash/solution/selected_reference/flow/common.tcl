# Shared settings for synth.tcl / flow.tcl (source after /app/pdk/setup.tcl).
# Cells whose layout and CDL disagree under the KLayout LVS deck (folded devices
# are not recombined), found by an LVS self-test of every library cell.
set ::env(DONT_USE_CELLS) [concat $::env(DONT_USE_CELLS) {
  sky130_fd_sc_hd__a2111oi_2 sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a21boi_2
  sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a31o_4 sky130_fd_sc_hd__ha_4
  sky130_fd_sc_hd__o2111a_4 sky130_fd_sc_hd__o211a_4 sky130_fd_sc_hd__o211ai_4
  sky130_fd_sc_hd__conb_1
}]
# Four-high transistor stacks: slow, and resized poorly on critical paths.
set ::env(DONT_USE_CELLS) [concat $::env(DONT_USE_CELLS) {
  sky130_fd_sc_hd__a2111oi_0 sky130_fd_sc_hd__a2111oi_1 sky130_fd_sc_hd__a2111oi_4
  sky130_fd_sc_hd__a2111o_1 sky130_fd_sc_hd__a2111o_2 sky130_fd_sc_hd__a2111o_4
  sky130_fd_sc_hd__o2111ai_1 sky130_fd_sc_hd__o2111ai_2 sky130_fd_sc_hd__o2111ai_4
  sky130_fd_sc_hd__o2111a_1 sky130_fd_sc_hd__o2111a_2
}]
# Enable flops: slow clock-to-Q; a plain flop plus mux is faster.
lappend ::env(DONT_USE_CELLS) sky130_fd_sc_hd__edfxtp_1 sky130_fd_sc_hd__edfxbp_1
if {[info exists ::env(EXTRA_DONT_USE)]} {
  set ::env(DONT_USE_CELLS) [concat $::env(DONT_USE_CELLS) $::env(EXTRA_DONT_USE)]
}
