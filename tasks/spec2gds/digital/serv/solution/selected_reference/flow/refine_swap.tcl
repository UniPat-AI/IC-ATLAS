# Refine extracted timing with equivalent input-pin swaps and a full reroute.
source /app/pdk/setup.tcl
set out_dir /app/out
set target_sdc /app/flow/refine_swap.sdc
if {[info exists ::env(EDB_OUT_DIR)]} { set out_dir $::env(EDB_OUT_DIR) }
if {[info exists ::env(EDB_SWAP_SDC)]} { set target_sdc $::env(EDB_SWAP_SDC) }
set_thread_count 4
edb_read_libs
read_db $out_dir/6_final.odb
read_sdc $target_sdc
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_propagated_clock [all_clocks]
global_route -allow_congestion -congestion_iterations 50
read_spef $out_dir/6_final.spef
set_dont_use $::env(DONT_USE_CELLS)
set_dont_use {sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a21oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21boi_4 sky130_fd_sc_hd__a211oi_2 sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a2111oi_2 sky130_fd_sc_hd__a2111oi_4}
remove_fillers
set block [ord::get_db_block]
array set before {}
foreach instance [$block getInsts] {
    set before([$instance getName]) [list [[$instance getMaster] getName] [$instance getLocation] [$instance getOrient]]
}
report_worst_slack -max -digits 6
repair_timing -setup -setup_margin 0.02 -max_passes 8 -skip_buffering -skip_gate_cloning -skip_buffer_removal -skip_size_down
detailed_placement
set changed_nets {}
foreach instance [$block getInsts] {
    set current [list [[$instance getMaster] getName] [$instance getLocation] [$instance getOrient]]
    if {[info exists before([$instance getName])] && $before([$instance getName]) eq $current} { continue }
    puts "Rerouting changed instance [$instance getName]"
    foreach pin [$instance getITerms] {
        set net [$pin getNet]
        if {$net ne "NULL" && [$net getSigType] ni {POWER GROUND}} { lappend changed_nets $net }
    }
}
foreach net [lsort -unique $changed_nets] {
    set wire [$net getWire]
    if {$wire ne "NULL"} { odb::dbWire_destroy $wire }
}
foreach net [$block getNets] {
    if {[$net getSigType] in {POWER GROUND}} { continue }
    set wire [$net getWire]
    if {$wire ne "NULL"} { odb::dbWire_destroy $wire }
}
global_connect
global_route -guide_file $out_dir/refine.guide -congestion_iterations 50
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin 20
global_route -guide_file $out_dir/refine.guide -congestion_iterations 50
detailed_route -output_drc $out_dir/refine_drc.rpt -droute_end_iter 40
for {set pass 0} {$pass < 3} {incr pass} {
    if {[check_antennas] == 0} { break }
    repair_antennas sky130_fd_sc_hd__diode_2 -iterations 1 -ratio_margin 20 -diode_only
    detailed_route -output_drc $out_dir/refine_drc.rpt -droute_end_iter 30
}
repair_pdn_vias -all
filler_placement $::env(FILL_CELLS)
global_connect
write_db $out_dir/6_final.odb
exec python3 /app/flow/finish.py > $out_dir/finish.log 2>@1
