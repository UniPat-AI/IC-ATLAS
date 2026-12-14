# Extra dont_use cells (sourced after /app/pdk/setup.tcl by synth.tcl and
# flow.tcl): these masters do not pass KLayout LVS against the stock deck
# (layout vs. CDL mismatch when checked cell by cell; see /app/tb/libchk).
foreach c {a21boi_2 a211oi_4 a21oi_2 a2111oi_2 a31o_4 ha_4 o2111a_4 o211a_4 o211ai_4} {
  lappend ::env(DONT_USE_CELLS) sky130_fd_sc_hd__$c
}
