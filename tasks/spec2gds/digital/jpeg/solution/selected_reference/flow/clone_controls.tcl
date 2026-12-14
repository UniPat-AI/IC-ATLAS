# Replicate registered controls by sink location before clock-tree synthesis.
set block [ord::get_db_block]
set core [$block getCoreArea]
set nx 2
set ny 2
if {[info exists ::env(CLONE_GRID)]} { lassign $::env(CLONE_GRID) nx ny }
set clone_names {scheduled_x[0] scheduled_x[1] scheduled_y}
if {[info exists ::env(CLONE_NETS)]} { set clone_names $::env(CLONE_NETS) }
set serial 0
foreach name $clone_names {
    set net [$block findNet $name]
    if {$net == "NULL"} { continue }
    set driver "NULL"
    set groups {}
    foreach term [$net getITerms] {
        if {[$term getIoType] == "OUTPUT"} { set driver $term; continue }
        if {[$term getIoType] != "INPUT"} { continue }
        lassign [[$term getInst] getLocation] x y
        set ix [expr {min($nx-1,max(0,int(($x-[$core xMin])*$nx/double([$core dx]))))}]
        set iy [expr {min($ny-1,max(0,int(($y-[$core yMin])*$ny/double([$core dy]))))}]
        dict lappend groups [list $ix $iy] $term
    }
    if {$driver == "NULL" || [dict size $groups] < 2} { continue }
    set original [$driver getInst]
    set master [$original getMaster]
    if {![string match sky130_fd_sc_hd__df* [$master getName]]} {
        error "Control $name does not have a flip-flop driver"
    }
    set first 1
    dict for {region sinks} $groups {
        if {$first} { set first 0; continue }
        set replica [odb::dbInst_create $block $master control_replica_$serial]
        set branch [odb::dbNet_create $block control_branch_$serial]
        $replica setOrient [$original getOrient]
        lassign $region ix iy
        set x [expr {int([$core xMin]+($ix+0.5)*[$core dx]/$nx)}]
        set y [expr {int([$core yMin]+($iy+0.5)*[$core dy]/$ny)}]
        $replica setLocation $x $y
        $replica setPlacementStatus PLACED
        foreach pin [$original getITerms] {
            set target [$replica findITerm [[$pin getMTerm] getName]]
            if {$pin == $driver} {
                $target connect $branch
            } elseif {[$pin getNet] != "NULL"} {
                $target connect [$pin getNet]
            }
        }
        foreach sink $sinks { $sink connect $branch }
        incr serial
    }
}
puts "Created $serial regional control-register replicas"
