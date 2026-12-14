read_spef $input_dir/6_final.spef
set block [ord::get_db_block]
set threshold 3.55
set accepted_slack 3.30
if {[info exists ::env(RECOVER_FA_SLACK)]} { set threshold $::env(RECOVER_FA_SLACK) }
proc swap_adder_master {name target} {
    set block [ord::get_db_block]
    set inst [$block findInst $name]
    set connections {}
    foreach terminal [$inst getITerms] {
        set pin [[$terminal getMTerm] getName]
        if {$target == "sky130_fd_sc_hd__fa_1" && $pin == "CI"} { set pin CIN }
        if {$target == "sky130_fd_sc_hd__fah_1" && $pin == "CIN"} { set pin CI }
        dict set connections $pin [$terminal getNet]
    }
    set orient [$inst getOrient]
    lassign [$inst getLocation] x y
    odb::dbInst_destroy $inst
    set inst [odb::dbInst_create $block [odb::dbDatabase_findMaster [ord::get_db] $target] $name]
    $inst setOrient $orient
    $inst setLocation $x $y
    $inst setPlacementStatus PLACED
    dict for {pin net} $connections {
        if {$net != "NULL"} { [$inst findITerm $pin] connect $net }
    }
}
set candidates {}
foreach inst [$block getInsts] {
    if {[[$inst getMaster] getName] != "sky130_fd_sc_hd__fah_1"} { continue }
    set name [$inst getName]
    set paths [find_timing_paths -through [get_cells $name] -path_delay max -group_path_count 1]
    if {[llength $paths] == 0} { continue }
    set slack [get_property [lindex $paths 0] slack]
    if {$slack >= $threshold} { lappend candidates [list $slack $name] }
}
set kept 0
set rejected 0
foreach candidate [lsort -real -decreasing -index 0 $candidates] {
    lassign $candidate original_slack name
    swap_adder_master $name sky130_fd_sc_hd__fa_1
    set paths [find_timing_paths -through [get_cells $name] -path_delay max -group_path_count 1]
    set slack [get_property [lindex $paths 0] slack]
    if {$slack < $accepted_slack} {
        swap_adder_master $name sky130_fd_sc_hd__fah_1
        incr rejected
    } else {
        puts "Recovered $name: slack $original_slack -> $slack"
        incr kept
    }
}
puts "Recovered $kept full adders; retained $rejected faster cells"
