for {set pass 0} {$pass < 4} {incr pass} {
    set count [check_antennas -report_file /app/out/antenna.rpt]
    if {$count == 0} {break}
    if {$pass == 3} {error "Detailed-route antenna repair did not converge"}
    set stream [open /app/out/antenna.rpt r]
    set report [read $stream]
    close $stream
    set violating_pins {}
    set pin_name ""
    foreach line [split $report \n] {
        if {[regexp {^  Pin:\s+(\S+)} $line -> name]} {set pin_name $name}
        if {[string match "*(VIOLATED)*" $line]} {dict set violating_pins $pin_name 1}
    }
    set block [ord::get_db_block]
    set master [[ord::get_db] findMaster sky130_fd_sc_hd__diode_2]
    set index 0
    foreach name [dict keys $violating_pins] {
        set pin [$block findITerm $name]
        if {$pin eq "NULL"} {error "Cannot find antenna terminal $name"}
        set sink [$pin getInst]
        set diode [odb::dbInst_create $block $master "route_ant_${pass}_${index}"]
        incr index
        $diode setOrient [$sink getOrient]
        lassign [$sink getLocation] x y
        $diode setLocation $x $y
        $diode setPlacementStatus PLACED
        [$diode findITerm DIODE] connect [$pin getNet]
    }
    global_connect
    detailed_placement
    # Rebuild signal routes after adding the protective diffusion terminals.
    foreach net [$block getNets] {
        set wire [$net getWire]
        if {$wire ne "NULL"} {odb::dbWire_destroy $wire}
    }
    global_route -guide_file /app/out/route.guide -congestion_iterations 50
    detailed_route -output_drc /app/out/route_drc.rpt -output_maze /app/out/route_maze.log
}
