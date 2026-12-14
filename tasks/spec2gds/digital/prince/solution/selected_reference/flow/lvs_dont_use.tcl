# Standard cells that fail a cell-level KLayout LVS compare (layout vs CDL) with
# /app/pdk/lvs/sky130hd.lylvs; excluded from synthesis and resizing.
set lvs_dont_use {
  sky130_fd_sc_hd__a2111oi_2 sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a21boi_2
  sky130_fd_sc_hd__a21oi_2   sky130_fd_sc_hd__a31o_4   sky130_fd_sc_hd__ha_4
  sky130_fd_sc_hd__o2111a_4  sky130_fd_sc_hd__o211a_4  sky130_fd_sc_hd__o211ai_4
}
