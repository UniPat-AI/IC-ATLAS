source /app/flow/compatible_cells.tcl
read_spef $input_dir/6_final.spef
set threshold 3.50
set accepted_slack 3.30
if {[info exists ::env(DRIVE_CANDIDATE_SLACK)]} { set threshold $::env(DRIVE_CANDIDATE_SLACK) }
if {[info exists ::env(DRIVE_ACCEPTED_SLACK)]} { set accepted_slack $::env(DRIVE_ACCEPTED_SLACK) }
set block [ord::get_db_block]
set candidates {}
foreach inst [$block getInsts] {
    set master [$inst getMaster]
    set old [$master getName]
    if {![regexp {^(sky130_fd_sc_hd__.+)_([0-9]+)$} $old -> base drive] || $drive<=1} { continue }
    if {[regexp {__(df|sd|ed|clk|fa|ha|fill|tap|diode)} $old]} { continue }
    set replacements {}
    foreach strength {1 2 4 6 8 12 16} {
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
puts "Drive-recovery candidates: [llength $candidates]"
set global_slack_floor [expr {[sta::worst_slack -max]-0.0002}]
set slew_floor [expr {min(0.01,max(0.0,0.8*[sta::max_slew_check_slack]))}]
set capacitance_floor [expr {min(0.0003,max(0.0,0.8*[sta::max_capacitance_check_slack]))}]
puts "Recovery margins: setup $global_slack_floor, slew $slew_floor, cap $capacitance_floor"
set kept 0
set rejected 0
foreach candidate [lsort -real -decreasing -index 0 $candidates] {
    lassign $candidate original_slack name old replacements
    set accepted 0
    foreach target $replacements {
        replace_cell $name $target
        set paths [find_timing_paths -through [get_cells $name] -path_delay max -group_path_count 1]
        set slack [get_property [lindex $paths 0] slack]
        if {$slack >= $accepted_slack && [sta::worst_slack -max] >= $global_slack_floor &&
            [sta::max_slew_check_slack] >= $slew_floor &&
            [sta::max_capacitance_check_slack] >= $capacitance_floor} {
            puts "Recovered drive $name: $old -> $target, slack $original_slack -> $slack"
            set accepted 1
            incr kept
            break
        }
        replace_cell $name $old
    }
    if {!$accepted} { incr rejected }
}
puts "Recovered $kept drive variants; retained $rejected original cells"
report_worst_slack -max -digits 6
report_check_types -max_slew -max_capacitance -max_fanout -violators > $result/recovery_drv.rpt
