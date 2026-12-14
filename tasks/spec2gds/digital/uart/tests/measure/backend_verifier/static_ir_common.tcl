set f [open $::env(IC_ATLAS_IR_OPENROAD_CHECKS) r]
set original [read $f]
close $f
set boundary {if {[catch {edb_extra::run} reason]} { edb_extra::fail setup $reason }}
set at [string first $boundary $original]
if {$at < 0 || $at != [string last $boundary $original]} { error helper_definition_boundary_changed }
eval [string range $original 0 [expr {$at-1}]]

proc ir_load_design {} {
    set_thread_count 2
    read_lef $::env(IC_ATLAS_IR_TECH_LEF)
    read_lef $::env(IC_ATLAS_IR_CELL_LEF)
    read_liberty $::env(IC_ATLAS_IR_LIBERTY)
    set ::trusted_pg [edb_extra::trusted_pg_masters]
    set ::trusted_ir [edb_extra::ir_technology_boundary]
    read_db $::env(IC_ATLAS_IR_ODB)
    set ::block [[[ord::get_db] getChip] getBlock]
    if {[$::block getName] ne $::env(IC_ATLAS_IR_TOP)} { error unexpected_design }
    read_sdc $::env(IC_ATLAS_IR_SDC)
    set_propagated_clock [all_clocks]
    set ::required [dict create VDD POWER VSS GROUND]
    set ::work $::env(IC_ATLAS_IR_OUTPUT)
    puts "IC_ATLAS_IR_OPENROAD_SHA256=[lindex [exec sha256sum [info nameofexecutable]] 0]"
}

proc ir_inventory {} {
    set dbu [$::block getDbUnitsPerMicron]
    set area [$::block getDieArea]
    set f [open $::work/die.tsv {WRONLY CREAT EXCL}]
    puts $f "dbu\txmin\tymin\txmax\tymax"
    puts $f [join [list $dbu [$area xMin] [$area yMin] [$area xMax] [$area yMax]] "\t"]
    close $f
    set f [open $::work/pg_shapes.tsv {WRONLY CREAT EXCL}]
    puts $f "net\tkind\tlayer\tlevel\txmin\tymin\txmax\tymax"
    foreach name {VDD VSS} {
        set net [$::block findNet $name]
        if {$net eq "NULL"} { error missing_supply }
        foreach swire [$net getSWires] {
            foreach box [$swire getWires] {
                if {[$box isVia]} { continue }
                set layer [$box getTechLayer]
                puts $f [join [list $name swire [$layer getName] [$layer getRoutingLevel] [$box xMin] [$box yMin] [$box xMax] [$box yMax]] "\t"]
            }
        }
    }
    close $f
    set f [open $::work/instances.tsv {WRONLY CREAT EXCL}]
    puts $f "instance\tmaster\ttype"
    set pins [open $::work/physical_pg_terminals.tsv {WRONLY CREAT EXCL}]
    puts $pins "instance\tpin\tnet\tgeometry_count"
    foreach inst [$::block getInsts] {
        set master [$inst getMaster]
        puts $f [join [list [$inst getName] [$master getName] [$master getType]] "\t"]
        foreach it [$inst getITerms] {
            set mt [$it getMTerm]
            if {[$mt getSigType] ni {POWER GROUND}} { continue }
            set count 0
            foreach mp [$mt getMPins] {
                foreach shape [$mp getGeometry] {
                    if {![$shape isVia] && [[$shape getTechLayer] getRoutingLevel] > 0} { incr count }
                }
            }
            set net [$it getNet]
            if {$net eq "NULL"} { error unconnected_physical_pg_terminal }
            puts $pins [join [list [$inst getName] [$mt getName] [$net getName] $count] "\t"]
        }
    }
    close $f
    close $pins
    edb_extra::check_pins $::block $::required $::work $::trusted_pg
    edb_extra::check_grid $::block $::required $::work
    edb_extra::install_ir_rc_model $::trusted_ir $::env(IC_ATLAS_IR_RC_SETUP) $::work
    if {$edb_extra::failed || !$edb_extra::pg_pin_coverage || !$edb_extra::pg_tool_ok || !$edb_extra::ir_rc_model_valid} {
        error ir_grid_inspection_failed
    }
}

# Test complete coverage in integer DBUs. Union intervals in each nonempty
# x-slab so neither overlaps nor coincident boundaries change the area test.
proc ir_union_covers {rects x0 y0 x1 y1} {
    set cuts [list $x0 $x1]
    set clipped {}
    foreach rect $rects {
        lassign $rect a b c d
        if {$a >= $x1 || $b >= $y1 || $c <= $x0 || $d <= $y0} { continue }
        lappend clipped $rect
        lappend cuts [expr {max($x0,$a)}] [expr {min($x1,$c)}]
    }
    set left $x0
    foreach right [lsort -integer -unique $cuts] {
        if {$right <= $left} { continue }
        set intervals {}
        foreach rect $clipped {
            lassign $rect a b c d
            if {$a <= $left && $c >= $right} { lappend intervals [list $b $d] }
        }
        set top $y0
        foreach pair [lsort -integer -index 0 $intervals] {
            lassign $pair b d
            if {$b > $top} { break }
            set top [expr {max($top,$d)}]
        }
        if {$top < $y1} { return 0 }
        set left $right
    }
    return 1
}

proc ir_check_supply_contacts {} {
    set dbu [$::block getDbUnitsPerMicron]
    set failed 0
    set report [open $::work/supply_contacts.tsv {WRONLY CREAT EXCL}]
    puts $report "net\tordinal\tcovered"
    foreach rail {VDD VSS} {
        set rects {}
        foreach swire [[$::block findNet $rail] getSWires] {
            foreach shape [$swire getWires] {
                if {[$shape isVia] || [[$shape getTechLayer] getName] ne "met5"} { continue }
                lappend rects [list [$shape xMin] [$shape yMin] [$shape xMax] [$shape yMax]]
            }
        }
        set ordinal 0
        set f [open $::work/$rail.loc r]
        while {[gets $f line] >= 0} {
            lassign [split $line ,] x y width voltage
            if {$width != 1.0} { error invalid_source_contact_width }
            set x [expr {round($x*$dbu)}]
            set y [expr {round($y*$dbu)}]
            set half [expr {$dbu/2}]
            set covered [ir_union_covers $rects [expr {$x-$half}] [expr {$y-$half}] \
                [expr {$x+$half}] [expr {$y+$half}]]
            puts $report "$rail\t$ordinal\t$covered"
            if {!$covered} { set failed 1 }
            incr ordinal
        }
        close $f
        if {$ordinal != 4} { error invalid_source_contact_count }
    }
    close $report
    puts "IC_ATLAS_IR_CONTACTS_CHECKED=1"
    if {$failed} {
        puts "IC_ATLAS_IR_DESIGN_REJECT=uncovered_supply_contact"
        exit 3
    }
}

# Only the all-contact solve supplies terminal voltages. Query PDNSim on the
# same extracted network for attribution. Keep the native voltage-source lines
# and the exact single-contact inputs, without duplicating large R/I tables.
proc ir_contact_sources {rail} {
    set all [open $::work/$rail.loc r]
    set index 0
    while {[gets $all line] >= 0} {
        set prefix $::work/$rail.$index
        set input [open $prefix.loc {WRONLY CREAT EXCL}]
        puts $input $line
        close $input
        write_pg_spice -net $rail -vsrc $prefix.loc $prefix.tmp
        set netlist [open $prefix.tmp r]
        set sources [open $prefix.sources {WRONLY CREAT EXCL}]
        set complete 0
        while {[gets $netlist record] >= 0} {
            if {[string index $record 0] eq "V"} { puts $sources $record }
            if {$record eq ".END"} { set complete 1 }
        }
        close $netlist
        close $sources
        if {!$complete} { error incomplete_contact_probe }
        file delete $prefix.tmp
        incr index
    }
    close $all
    if {$index != 4} { error missing_contact_probe }
    puts "IC_ATLAS_IR_SOURCE_PROBES=$rail,$index"
}
