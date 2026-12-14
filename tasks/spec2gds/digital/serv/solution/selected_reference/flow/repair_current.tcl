source /app/pdk/setup.tcl
set_thread_count 4
edb_read_libs
read_db /app/out/6_final.odb
read_sdc /app/constraint.sdc
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_propagated_clock [all_clocks]
set_dont_use $::env(DONT_USE_CELLS)
set_dont_use {sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a21oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21boi_4 sky130_fd_sc_hd__a211oi_2 sky130_fd_sc_hd__a211oi_4}
remove_fillers
set block [ord::get_db_block]
foreach inst [$block getInsts] {
    set master [[$inst getMaster] getName]
    if {$master ni {sky130_fd_sc_hd__a211oi_2 sky130_fd_sc_hd__a211oi_4}} { continue }
    foreach pin [$inst getITerms] {
        set net [$pin getNet]
        if {$net eq "NULL" || [$net getSigType] in {POWER GROUND}} { continue }
        set wire [$net getWire]
        if {$wire ne "NULL"} { odb::dbWire_destroy $wire }
    }
    replace_cell [$inst getName] sky130_fd_sc_hd__a211oi_1
}
estimate_parasitics -placement
repair_design -slew_margin 15 -cap_margin 15
detailed_placement
global_connect
global_route -congestion_iterations 50
detailed_route -output_drc /app/out/current_repair_drc.rpt -droute_end_iter 30
for {set pass 0} {$pass < 3} {incr pass} {
    if {[check_antennas] == 0} { break }
    repair_antennas sky130_fd_sc_hd__diode_2 -iterations 1 -ratio_margin 20 -diode_only
    detailed_route -output_drc /app/out/current_repair_drc.rpt -droute_end_iter 30
}
filler_placement $::env(FILL_CELLS)
global_connect
write_db /app/out/6_final.odb
exec python3 /app/flow/finish.py > /app/out/finish.log 2>@1
