# Library cells whose GDS does not compare to their CDL under the LVS deck
# (split series stacks in the multi-finger layouts); found by per-cell LVS.
set ::env(LVS_BAD_CELLS) {
  sky130_fd_sc_hd__a2111oi_2 sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a21boi_2
  sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a31o_4 sky130_fd_sc_hd__ha_4
  sky130_fd_sc_hd__o2111a_4 sky130_fd_sc_hd__o211a_4 sky130_fd_sc_hd__o211ai_4
}
