source /app/pdk/setup.tcl
source /app/flow/cells.tcl
set out_dir $::env(NANO_OUT)
set_thread_count 4
edb_read_libs
read_db $::env(NANO_REPAIR_INPUT)
read_sdc /app/constraint.sdc
set repair_clock 8
if {[info exists ::env(NANO_CLOCK_NS)]} { set repair_clock $::env(NANO_CLOCK_NS) }
create_clock -name core_clock -period $repair_clock [get_ports clk]
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_propagated_clock [all_clocks]
set_dont_use $nano_dont_use
remove_fillers
set block [ord::get_db_block]
proc signal_net {net} {
    expr {[$net getSigType] != "POWER" && [$net getSigType] != "GROUND"}
}
proc signature {net} {
    set pins {}
    foreach pin [$net getITerms] {
        lappend pins "[[$pin getInst] getName]/[[$pin getMTerm] getName]"
    }
    return [lsort $pins]
}
set positions [dict create]
set connections [dict create]
foreach inst [$block getInsts] {
    dict set positions [$inst getName] [list [$inst getLocation] [[$inst getMaster] getName]]
}
foreach net [$block getNets] {
    if {[signal_net $net]} { dict set connections [$net getName] [signature $net] }
}
foreach inst [$block getInsts] {
    set master_name [[$inst getMaster] getName]
    if {[dict exists $nano_cell_replacements $master_name]} {
        replace_cell [$inst getName] [dict get $nano_cell_replacements $master_name]
    }
}
if {[info exists ::env(NANO_REPAIR_SIZES)]} {
    foreach {instance master} $::env(NANO_REPAIR_SIZES) {
        replace_cell $instance $master
    }
}
estimate_parasitics -placement
repair_design -slew_margin 15 -cap_margin 15
repair_timing -hold -hold_margin 0.25 -allow_setup_violations -max_buffer_percent 30
detailed_placement
if {[info exists ::env(NANO_REPAIR_ANT)] && $::env(NANO_REPAIR_ANT)} {
    check_antennas -report_file $out_dir/initial_antenna.rpt
    repair_antennas sky130_fd_sc_hd__diode_2 -diode_only -iterations 1 -ratio_margin 30 -allow_congestion
}
global_connect
set route_nets {}
foreach inst [$block getInsts] {
    set name [$inst getName]
    set position [list [$inst getLocation] [[$inst getMaster] getName]]
    if {![dict exists $positions $name] || $position != [dict get $positions $name]} {
        foreach pin [$inst getITerms] {
            set net [$pin getNet]
            if {$net != "NULL" && [signal_net $net]} { lappend route_nets [$net getName] }
        }
    }
}
foreach net [$block getNets] {
    if {![signal_net $net]} { continue }
    set name [$net getName]
    if {![dict exists $connections $name] || [signature $net] != [dict get $connections $name]} {
        lappend route_nets $name
    }
}
set route_nets [lsort -unique $route_nets]
puts "Repair routes ([llength $route_nets]): $route_nets"
foreach name $route_nets {
    set net [$block findNet $name]
    set wire [$net getWire]
    if {$wire != "NULL"} { odb::dbWire_destroy $wire }
    grt::add_net_to_route $net
}
global_route -congestion_iterations 50 -allow_congestion
write_db $out_dir/5_global.odb
write_verilog $out_dir/5_global.v
exec bash /app/tb/test_global.sh $out_dir
source /app/flow/finish.tcl
