# Cells whose GDS layout does not match their CDL under the klayout LVS deck
# (/app/pdk/lvs/sky130hd.lylvs: split series stacks vs. m=2 in the CDL, found
# by /app/work/libcheck); keep them out of synthesis and optimization.
foreach c {a2111oi_2 a211oi_4 a21boi_2 a21oi_2 a31o_4 ha_4 o2111a_4 o211a_4 o211ai_4 conb_1} {
  lappend ::env(DONT_USE_CELLS) sky130_fd_sc_hd__$c
}
