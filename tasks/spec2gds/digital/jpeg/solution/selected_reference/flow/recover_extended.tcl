source /app/flow/compatible_cells.tcl
read_spef $input_dir/6_final.spef
set block [ord::get_db_block]
set threshold 3.23
set accepted_slack 3.205
if {[info exists ::env(EXTENDED_CANDIDATE_SLACK)]} { set threshold $::env(EXTENDED_CANDIDATE_SLACK) }
if {[info exists ::env(EXTENDED_ACCEPTED_SLACK)]} { set accepted_slack $::env(EXTENDED_ACCEPTED_SLACK) }
set setup_floor [expr {[sta::worst_slack -max]-0.0002}]
set hold_floor [expr {max(0.20,[sta::worst_slack -min]-0.005)}]
set slew_floor [expr {min(0.005,max(0.0,0.8*[sta::max_slew_check_slack]))}]
set capacitance_floor [expr {min(0.0001,max(0.0,0.8*[sta::max_capacitance_check_slack]))}]
puts "Extended-recovery margins: setup $setup_floor, hold $hold_floor, slew $slew_floor, cap $capacitance_floor"
set candidates {}
foreach inst [$block getInsts] {
    set master [$inst getMaster]
    set old [$master getName]
    if {![regexp {^(sky130_fd_sc_hd__.+)_([0-9]+)$} $old -> base drive] || $drive<1} { continue }
    if {[regexp {__(clk|fill|tap|diode|conb)} $old]} { continue }
    set avoid [odb::dbBoolProperty_find $inst edb_avoid_fah]
    if {$avoid != "NULL" && [$avoid getValue]} { continue }
    set replacements {}
    foreach strength {0 1 2 4 6 8 12 16} {
        if {$strength >= $drive || "${base}_$strength" in $incompatible_cells} { continue }
        set target [odb::dbDatabase_findMaster [ord::get_db] ${base}_$strength]
        if {$target != "NULL" && [$target getWidth] < [$master getWidth]} {
            lappend replacements ${base}_$strength
        }
    }
    if {![llength $replacements]} { continue }
    set name [$inst getName]
    set paths [find_timing_paths -through [get_cells $name] -path_delay max -group_path_count 1]
    if {![llength $paths]} { continue }
    set slack [get_property [lindex $paths 0] slack]
    if {$slack >= $threshold} { lappend candidates [list $slack $name $old $replacements] }
}
puts "Extended-recovery candidates: [llength $candidates]"
set kept 0
set saved 0
foreach candidate [lsort -real -decreasing -index 0 $candidates] {
    lassign $candidate original_slack name old replacements
    set original [odb::dbDatabase_findMaster [ord::get_db] $old]
    foreach target $replacements {
        replace_cell $name $target
        set paths [find_timing_paths -through [get_cells $name] -path_delay max -group_path_count 1]
        set slack [get_property [lindex $paths 0] slack]
        if {$slack >= $accepted_slack && [sta::worst_slack -max] >= $setup_floor &&
            [sta::worst_slack -min] >= $hold_floor &&
            [sta::max_slew_check_slack] >= $slew_floor &&
            [sta::max_capacitance_check_slack] >= $capacitance_floor} {
            set replacement [odb::dbDatabase_findMaster [ord::get_db] $target]
            incr saved [expr {([$original getWidth]-[$replacement getWidth])*[$original getHeight]}]
            puts "Extended recovery $name: $old -> $target, slack $original_slack -> $slack"
            incr kept
            break
        }
        replace_cell $name $old
    }
}
set units [$block getDbUnitsPerMicron]
puts "Extended recovery retained $kept cells, saved [expr {double($saved)/$units/$units}] um2"
report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
report_check_types -max_slew -max_capacitance -max_fanout -violators > $result/recovery_drv.rpt

