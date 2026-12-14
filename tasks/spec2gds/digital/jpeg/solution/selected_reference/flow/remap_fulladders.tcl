read_spef $input_dir/6_final.spef
set threshold 2.75
if {[info exists ::env(FA_SLACK_MAX)]} { set threshold $::env(FA_SLACK_MAX) }
set endpoint_paths 1
if {[info exists ::env(FA_ENDPOINT_PATHS)]} { set endpoint_paths $::env(FA_ENDPOINT_PATHS) }
report_checks -path_delay max -group_path_count 500 -endpoint_path_count $endpoint_paths -slack_max $threshold > $result/fulladder_paths.rpt
set selected {}
set report [open $result/fulladder_paths.rpt r]
while {[gets $report line] >= 0} {
    if {[regexp { ([^ ]+)/[A-Z_]+ \(sky130_fd_sc_hd__fa_[124]\)} $line -> name]} {
        dict set selected $name 1
    }
}
close $report
if {[info exists ::env(FA_FORCE)]} {
    foreach name $::env(FA_FORCE) { dict set selected $name 1 }
}
set block [ord::get_db_block]
set master [odb::dbDatabase_findMaster [ord::get_db] sky130_fd_sc_hd__fah_1]
set count 0
foreach name [dict keys $selected] {
    set inst [$block findInst $name]
    if {$inst == "NULL"} { error "Missing full adder $name" }
    set avoid [odb::dbBoolProperty_find $inst edb_avoid_fah]
    if {$avoid != "NULL" && [$avoid getValue]} {
        puts "Retaining $name's repaired pin-access geometry"
        continue
    }
    if {[[$inst getMaster] getName] == "sky130_fd_sc_hd__fah_1"} { continue }
    if {![regexp {sky130_fd_sc_hd__fa_[124]$} [[$inst getMaster] getName]]} {
        error "Unexpected full-adder master for $name"
    }
    set connections {}
    foreach terminal [$inst getITerms] {
        set pin [[$terminal getMTerm] getName]
        if {$pin == "CIN"} { set pin CI }
        dict set connections $pin [$terminal getNet]
    }
    set orientation [$inst getOrient]
    lassign [$inst getLocation] x y
    odb::dbInst_destroy $inst
    set replacement [odb::dbInst_create $block $master $name]
    $replacement setOrient $orientation
    $replacement setLocation $x $y
    $replacement setPlacementStatus PLACED
    dict for {pin net} $connections {
        if {$net != "NULL"} { [$replacement findITerm $pin] connect $net }
    }
    incr count
}
puts "Remapped $count timing-critical full adders to fah_1"
