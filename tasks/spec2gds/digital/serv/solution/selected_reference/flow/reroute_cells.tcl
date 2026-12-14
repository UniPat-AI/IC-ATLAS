source /app/pdk/setup.tcl
set_thread_count 4
edb_read_libs
read_db /app/out/6_final.odb
read_sdc /app/constraint.sdc
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_propagated_clock [all_clocks]
remove_fillers
set block [ord::get_db_block]
foreach name {_1887_ _2136_} {
    set inst [$block findInst $name]
    foreach pin [$inst getITerms] {
        set net [$pin getNet]
        if {$net eq "NULL" || [$net getSigType] in {POWER GROUND}} { continue }
        set wire [$net getWire]
        if {$wire ne "NULL"} { odb::dbWire_destroy $wire }
    }
}
detailed_route -output_drc /app/out/cell_repair_drc.rpt -droute_end_iter 30
if {[check_antennas] != 0} {
    repair_antennas sky130_fd_sc_hd__diode_2 -iterations 1 -ratio_margin 20 -diode_only
    detailed_route -output_drc /app/out/cell_repair_drc.rpt -droute_end_iter 30
}
filler_placement $::env(FILL_CELLS)
global_connect
write_db /app/out/6_final.odb
exec python3 /app/flow/finish.py > /app/out/finish.log 2>@1
