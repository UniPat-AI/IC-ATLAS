# Cells whose layout does not match their CDL under the supplied KLayout LVS
# deck (found by an all-cells LVS run); keep them out of synthesis and repair.
lappend ::env(DONT_USE_CELLS) \
  sky130_fd_sc_hd__a2111oi_2 sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a21boi_2 \
  sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a31o_4 sky130_fd_sc_hd__ha_4 \
  sky130_fd_sc_hd__o2111a_4 sky130_fd_sc_hd__o211a_4 sky130_fd_sc_hd__o211ai_4
