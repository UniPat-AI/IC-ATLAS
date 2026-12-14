source /app/flow/compatible_cells.tcl
read_spef $input_dir/6_final.spef
set block [ord::get_db_block]
set target_slack 3.27
if {[info exists ::env(CRITICAL_TARGET_SLACK)]} { set target_slack $::env(CRITICAL_TARGET_SLACK) }
set setup_floor [expr {[sta::worst_slack -max]-0.0001}]
set hold_floor [expr {max(0.20,[sta::worst_slack -min]-0.005)}]
set units [$block getDbUnitsPerMicron]
set critical_touched_nets {}
set minimum_gain 0.001
if {[info exists ::env(CRITICAL_MINIMUM_GAIN)]} { set minimum_gain $::env(CRITICAL_MINIMUM_GAIN) }

proc critical_replace {name target} {
    set block [ord::get_db_block]
    set inst [$block findInst $name]
    set old [[$inst getMaster] getName]
    if {![regexp {sky130_fd_sc_hd__fa(h)?_[124]$} $old]} {
        replace_cell $name $target
        return
    }
    set connections {}
    foreach terminal [$inst getITerms] {
        set pin [[$terminal getMTerm] getName]
        if {$target == "sky130_fd_sc_hd__fah_1" && $pin == "CIN"} { set pin CI }
        if {$target != "sky130_fd_sc_hd__fah_1" && $pin == "CI"} { set pin CIN }
        dict set connections $pin [$terminal getNet]
        set net [$terminal getNet]
        if {$net != "NULL" && ![$net isSpecial]} { dict set ::critical_touched_nets [$net getName] $net }
    }
    set orientation [$inst getOrient]
    lassign [$inst getLocation] x y
    odb::dbInst_destroy $inst
    set replacement [odb::dbInst_create $block [odb::dbDatabase_findMaster [ord::get_db] $target] $name]
    $replacement setOrient $orientation
    $replacement setLocation $x $y
    $replacement setPlacementStatus PLACED
    dict for {pin net} $connections {
        if {$net != "NULL"} { [$replacement findITerm $pin] connect $net }
    }
    # Destroying an ITerm also invalidates its extracted parasitic attachment.
    read_spef $::input_dir/6_final.spef
}

set added_area 0
set kept 0
for {set iteration 0} {$iteration < 45} {incr iteration} {
    set initial_slack [sta::worst_slack -max]
    if {$initial_slack >= $target_slack || $added_area > 500} { break }
    report_checks -path_delay max -group_path_count 1 -format full_clock_expanded -digits 6 > $result/critical_trial.rpt
    set report [open $result/critical_trial.rpt r]
    set names {}
    set endpoint ""
    while {[gets $report line] >= 0} {
        if {[regexp {^Endpoint: ([^ ]+)} $line -> endpoint_name]} { set endpoint $endpoint_name }
        if {[regexp { ([^ ]+)/[A-Z_]+ \((sky130_fd_sc_hd__[^)]+)\)} $line -> name master]} {
            if {![regexp {__(clk|df|sd|ed)} $master]} { dict set names $name $master }
        }
    }
    close $report
    if {$endpoint == ""} { error "No critical endpoint found" }
    set initial_path [find_timing_paths -to [get_cells $endpoint] -path_delay max -group_path_count 1]
    set endpoint_slack [get_property [lindex $initial_path 0] slack]
    set best {}
    set best_score 0
    dict for {name old} $names {
        set inst [$block findInst $name]
        if {$inst == "NULL"} { continue }
        set avoid [odb::dbBoolProperty_find $inst edb_avoid_fah]
        if {$avoid != "NULL" && [$avoid getValue]} { continue }
        set original [$inst getMaster]
        set replacements {}
        if {[regexp {sky130_fd_sc_hd__fa_[124]$} $old]} {
            lappend replacements sky130_fd_sc_hd__fah_1
        } elseif {[regexp {^(sky130_fd_sc_hd__.+)_([0-9]+)$} $old -> base drive]} {
            foreach strength {1 2 4 6 8 12 16} {
                if {$strength <= $drive || $strength > max(2,2*$drive) || "${base}_$strength" in $incompatible_cells} { continue }
                set target [odb::dbDatabase_findMaster [ord::get_db] ${base}_$strength]
                if {$target != "NULL"} { lappend replacements ${base}_$strength }
            }
        }
        foreach target $replacements {
            set replacement [odb::dbDatabase_findMaster [ord::get_db] $target]
            set cost [expr {double(([$replacement getWidth]-[$original getWidth])*[$original getHeight])/$units/$units}]
            critical_replace $name $target
            set trial [find_timing_paths -to [get_cells $endpoint] -path_delay max -group_path_count 1]
            set slack [get_property [lindex $trial 0] slack]
            set global_slack [sta::worst_slack -max]
            set gain [expr {$slack-$endpoint_slack}]
            if {[info exists ::env(CRITICAL_DEBUG)] && $::env(CRITICAL_DEBUG)} {
                puts "TRIAL $name $target gain=$gain global=$global_slack hold=[sta::worst_slack -min] slew=[sta::max_slew_check_slack] cap=[sta::max_capacitance_check_slack]"
            }
            if {$gain > $minimum_gain && $global_slack >= max($setup_floor,$initial_slack-0.0001) &&
                [sta::worst_slack -min] >= $hold_floor &&
                [sta::max_slew_check_slack] >= 0 && [sta::max_capacitance_check_slack] >= 0} {
                set score [expr {$gain/sqrt(max(1.0,$cost))}]
                if {$score > $best_score} {
                    set best [list $name $old $target $cost $slack $global_slack]
                    set best_score $score
                }
            }
            critical_replace $name $old
        }
    }
    if {![llength $best]} {
        puts "No useful cell replacement for $endpoint at slack $endpoint_slack"
        break
    }
    lassign $best name old target cost slack global_slack
    critical_replace $name $target
    set added_area [expr {$added_area+$cost}]
    incr kept
    puts "Critical refinement $name: $old -> $target; endpoint $endpoint $endpoint_slack -> $slack, global $initial_slack -> $global_slack"
}
puts "Critical refinement retained $kept replacements, added $added_area um2"
report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
report_check_types -max_slew -max_capacitance -max_fanout -violators > $result/refinement_drv.rpt
foreach net [dict values $critical_touched_nets] {
    if {[$net getWire] != "NULL"} { odb::dbWire_destroy [$net getWire] }
}

