# Cells this flow must not use, on top of the platform's DONT_USE_CELLS.
# Their multi-finger series stacks do not match their CDL under the LVS deck
# (found by tb/signoff/cellscan/mkscan.py). conb_1 carries a CDL resistor.
set ::lvs_bad_cells {}
foreach c {a2111oi_2 a211oi_4 a21boi_2 a21oi_2 a31o_4 ha_4 o2111a_4 o211a_4 o211ai_4} {
  lappend ::lvs_bad_cells sky130_fd_sc_hd__$c
}
