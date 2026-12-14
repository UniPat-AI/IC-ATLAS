source /app/pdk/setup.tcl
set result $::env(RESULT_DIR)
set input_dir $::env(INPUT_DIR)
file mkdir $result
set eco_threads 4
if {[info exists ::env(THREADS)]} { set eco_threads $::env(THREADS) }
set_thread_count $eco_threads
edb_read_lefs
edb_read_libs
read_db $input_dir/6_final.odb
remove_fillers
proc edb_net_members {net} {
    set members {}
    foreach term [$net getITerms] {
        lappend members [list iterm [[$term getInst] getName] [[$term getMTerm] getName]]
    }
    foreach term [$net getBTerms] { lappend members [list bterm [$term getName]] }
    return [lsort $members]
}
set nets_before {}
foreach net [[ord::get_db_block] getNets] {
    if {![$net isSpecial]} { dict set nets_before [$net getName] [edb_net_members $net] }
}
set before {}
foreach inst [[ord::get_db_block] getInsts] {
    dict set before [$inst getName] [list [$inst getLocation] [$inst getOrient] [[$inst getMaster] getName]]
}
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
set_dont_use $::env(DONT_USE_CELLS)
source $::env(PLATFORM_DIR)/fastroute.tcl
set_global_routing_layer_adjustment met1 0.65
if {[info exists ::env(ECO_INIT_ROUTE)] && $::env(ECO_INIT_ROUTE)} {
    global_route -congestion_iterations 100 -allow_congestion
}
if {[info exists ::env(ECO_FIXES)]} { source $::env(ECO_FIXES) }
source /app/flow/compatible_cells.tcl
if {[info exists ::env(TIMING_ECO_PERIOD)]} {
    read_spef $input_dir/6_final.spef
    create_clock -name core_clock -period $::env(TIMING_ECO_PERIOD) [get_ports clk]
    set_propagated_clock [all_clocks]
    set repair_args [list -setup -repair_tns 100 -max_passes 20 -skip_buffer_removal]
    set pin_swap_only [expr {[info exists ::env(ECO_PIN_SWAP_ONLY)] && $::env(ECO_PIN_SWAP_ONLY)}]
    lappend repair_args -skip_buffering -skip_gate_cloning
    if {!$pin_swap_only} { lappend repair_args -skip_pin_swap }
    repair_timing {*}$repair_args
}
if {[info exists ::env(AUTO_DRIVERS)] && $::env(AUTO_DRIVERS)} {
    source /app/flow/repair_driver_cells.tcl
}
if {[info exists ::env(AUTO_HOLD)] && $::env(AUTO_HOLD)} {
    read_spef $input_dir/6_final.spef
    repair_timing -hold -hold_margin 0.20 -allow_setup_violations -max_buffer_percent 30
}
set report [open $input_dir/antenna.rpt r]
set block [ord::get_db_block]
set diode [odb::dbDatabase_findMaster [ord::get_db] sky130_fd_sc_hd__diode_2]
set seen {}
set serial 0
while {[gets $report line] >= 0} {
    if {[regexp {^Net: (.*)$} $line -> name]} {
        set net [$block findNet $name]
        if {$net == "NULL"} { set net [$block findNet [string map {\\ {}} $name]] }
        if {$net == "NULL"} { error "Missing net $name" }
    }
    if {[regexp {^  Pin: +([^ ]+) } $line -> pin]} { set sink $pin }
    if {[string match *VIOLATED* $line] && ![dict exists $seen $sink]} {
        dict set seen $sink 1
        set inst [$block findInst [string range $sink 0 [expr {[string last / $sink]-1}]]]
        lassign [$inst getLocation] x y
        for {set copy 0} {$copy < 2} {incr copy} {
            while {[$block findInst eco_diode_$serial] != "NULL"} { incr serial }
            set added [odb::dbInst_create $block $diode eco_diode_$serial]
            $added setOrient [$inst getOrient]
            $added setLocation [expr {$x+[$diode getWidth]*($copy+1)}] $y
            $added setPlacementStatus PLACED
            [$added findITerm DIODE] connect $net
            incr serial
        }
    }
}
close $report
puts "Protected [dict size $seen] antenna sinks"
detailed_placement
global_connect
global_route -congestion_iterations 50
set changed {}
foreach inst [$block getInsts] {
    set name [$inst getName]
    set after [list [$inst getLocation] [$inst getOrient] [[$inst getMaster] getName]]
    if {![dict exists $before $name] || [dict get $before $name] != $after} {
        foreach term [$inst getITerms] {
            set net [$term getNet]
            if {$net != "NULL" && ![$net isSpecial]} { dict set changed [$net getName] $net }
        }
    }
}
# Pin swaps and cloning can change connectivity without moving an instance.
foreach net [$block getNets] {
    if {[$net isSpecial]} { continue }
    set name [$net getName]
    if {![dict exists $nets_before $name] || [dict get $nets_before $name] ne [edb_net_members $net]} {
        dict set changed $name $net
    }
}
foreach net [dict values $changed] {
    if {[$net getWire] != "NULL"} { odb::dbWire_destroy [$net getWire] }
}
puts "Rebuilding routes for [dict size $changed] nets affected by placement or cell changes"
write_db $result/5_global.odb
source /app/flow/finish.tcl
source /app/flow/finalize.tcl
