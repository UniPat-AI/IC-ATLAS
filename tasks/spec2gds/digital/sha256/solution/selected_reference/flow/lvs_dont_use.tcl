# Cells whose layout does not LVS-match its CDL subckt with the KLayout deck
# (every library cell was compared), plus the tie cell whose CDL subckt uses an
# unparsable "short" resistor.  The design needs no tie cells.
lappend ::env(DONT_USE_CELLS) \
  sky130_fd_sc_hd__a2111oi_2 sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a21boi_2 \
  sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a31o_4 sky130_fd_sc_hd__ha_4 \
  sky130_fd_sc_hd__o2111a_4 sky130_fd_sc_hd__o211a_4 sky130_fd_sc_hd__o211ai_4 \
  sky130_fd_sc_hd__conb_1
