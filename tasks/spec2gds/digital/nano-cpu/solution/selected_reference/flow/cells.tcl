# These strength variants fail isolated GDS-to-CDL device comparison.
# Their replacement variants have passed the same check.
set nano_cell_replacements [dict create \
    sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a21oi_1 \
    sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a211oi_2 \
    sky130_fd_sc_hd__a2111oi_2 sky130_fd_sc_hd__a2111oi_1 \
    sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21boi_1 \
    sky130_fd_sc_hd__a31o_4 sky130_fd_sc_hd__a31o_2 \
    sky130_fd_sc_hd__o2111a_4 sky130_fd_sc_hd__o2111a_2 \
    sky130_fd_sc_hd__o211a_4 sky130_fd_sc_hd__o211a_2 \
    sky130_fd_sc_hd__o211ai_4 sky130_fd_sc_hd__o211ai_2]
set nano_dont_use [concat $::env(DONT_USE_CELLS) [dict keys $nano_cell_replacements]]
