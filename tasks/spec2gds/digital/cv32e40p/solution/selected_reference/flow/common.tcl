# shared by synth.tcl and flow.tcl (source after /app/pdk/setup.tcl)
# cells whose GDS and CDL views disagree in the klayout LVS deck (device level)
set lvs_bad_cells {a2111oi_2 a211oi_4 a21boi_2 a21oi_2 a31o_4 ha_4 o2111a_4 o211a_4 o211ai_4}
foreach c $lvs_bad_cells { lappend ::env(DONT_USE_CELLS) sky130_fd_sc_hd__$c }
