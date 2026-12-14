# These drive variants do not match their supplied CDL device topology.
set incompatible_cells {sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a2111oi_2 sky130_fd_sc_hd__a31o_4 sky130_fd_sc_hd__o2111a_4 sky130_fd_sc_hd__o211a_4 sky130_fd_sc_hd__o211ai_4}
set_dont_use $incompatible_cells
foreach inst [[ord::get_db_block] getInsts] {
    set master [[$inst getMaster] getName]
    switch $master {
        sky130_fd_sc_hd__a211oi_4 { replace_cell [$inst getName] sky130_fd_sc_hd__a211oi_2 }
        sky130_fd_sc_hd__a21boi_2 { replace_cell [$inst getName] sky130_fd_sc_hd__a21boi_4 }
        sky130_fd_sc_hd__a21oi_2 { replace_cell [$inst getName] sky130_fd_sc_hd__a21oi_4 }
        sky130_fd_sc_hd__a2111oi_2 { replace_cell [$inst getName] sky130_fd_sc_hd__a2111oi_4 }
        sky130_fd_sc_hd__a31o_4 { replace_cell [$inst getName] sky130_fd_sc_hd__a31o_2 }
        sky130_fd_sc_hd__o2111a_4 { replace_cell [$inst getName] sky130_fd_sc_hd__o2111a_2 }
        sky130_fd_sc_hd__o211a_4 { replace_cell [$inst getName] sky130_fd_sc_hd__o211a_2 }
        sky130_fd_sc_hd__o211ai_4 { replace_cell [$inst getName] sky130_fd_sc_hd__o211ai_2 }
    }
}
