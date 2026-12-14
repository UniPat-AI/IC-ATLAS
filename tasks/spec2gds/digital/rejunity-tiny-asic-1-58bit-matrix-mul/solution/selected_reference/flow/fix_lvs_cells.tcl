source /app/pdk/setup.tcl
lappend ::env(DONT_USE_CELLS) sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a21oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21boi_4 sky130_fd_sc_hd__a211oi_4
set_thread_count 4
edb_read_libs
read_db /app/out/6_final.odb
read_sdc /app/constraint.sdc
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_propagated_clock [all_clocks]
set_dont_use $::env(DONT_USE_CELLS)
remove_fillers
set block [ord::get_db_block]
foreach inst [$block getInsts] {
    set type [[$inst getMaster] getName]
    if {$type eq "sky130_fd_sc_hd__a211oi_4"} {
        replace_cell [$inst getName] sky130_fd_sc_hd__a211oi_2
    } elseif {$type in {sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a21oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21boi_4}} {
        regsub {_[24]$} $type {_1} replacement
        replace_cell [$inst getName] $replacement
    }
}
detailed_placement
foreach net [$block getNets] {
    set wire [$net getWire]
    if {$wire ne "NULL"} {odb::dbWire_destroy $wire}
}
global_route -guide_file /app/out/route.guide -congestion_iterations 50
estimate_parasitics -global_routing
repair_design -slew_margin 15 -cap_margin 15
detailed_placement
global_route -guide_file /app/out/route.guide -congestion_iterations 50
detailed_route -output_drc /app/out/route_drc.rpt -output_maze /app/out/route_maze.log
source /app/flow/finish.tcl
