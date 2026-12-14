for {set ant_pass 0} {$ant_pass < 4} {incr ant_pass} {
    set route_name [expr {$ant_pass == 0 ? "route" : "antenna_route_$ant_pass"}]
    detailed_route -output_drc $out_dir/${route_name}_drc.rpt -output_maze $out_dir/${route_name}_maze.log -droute_end_iter 40 -drc_report_iter_step 5 -clean_patches
    if {![design_is_routed -verbose]} { error "Incomplete detailed routing" }
    if {[file size $out_dir/${route_name}_drc.rpt] != 0} {
        write_db $out_dir/6_incomplete_route.odb
        error "Detailed routing still has design-rule violations"
    }
    set remaining [check_antennas -report_file $out_dir/${route_name}_antenna.rpt]
    if {$remaining == 0} { break }
    write_db $out_dir/6_route.odb
    if {$ant_pass == 3} { error "Post-route antenna repair did not converge" }
    set antenna_positions [dict create]
    foreach inst [[ord::get_db_block] getInsts] {
        dict set antenna_positions [$inst getName] [$inst getLocation]
    }
    repair_antennas sky130_fd_sc_hd__diode_2 -diode_only -iterations 1 -ratio_margin 0
    global_connect
    check_placement -verbose
    set antenna_routes [dict create]
    foreach inst [[ord::get_db_block] getInsts] {
        set name [$inst getName]
        if {![dict exists $antenna_positions $name] ||
            [$inst getLocation] != [dict get $antenna_positions $name]} {
            foreach pin [$inst getITerms] {
                set net [$pin getNet]
                if {$net != "NULL" && [$net getSigType] ni {POWER GROUND}} {
                    dict set antenna_routes [$net getName] $net
                }
            }
        }
    }
    dict for {name net} $antenna_routes {
        set wire [$net getWire]
        if {$wire != "NULL"} { odb::dbWire_destroy $wire }
        grt::add_net_to_route $net
        puts "Rebuilding antenna repair route $name"
    }
    global_route -congestion_iterations 50 -allow_congestion
}
repair_pdn_vias -all
filler_placement $::env(FILL_CELLS)
global_connect
check_placement -verbose
check_antennas -report_file $out_dir/antenna.rpt
check_power_grid -net VDD -error_file $out_dir/vdd_check.rpt
check_power_grid -net VSS -error_file $out_dir/vss_check.rpt
write_db $out_dir/6_final.odb
write_def $out_dir/6_final.def
write_verilog $out_dir/6_final.v
write_cdl -include_fillers -masters /app/pdk/cdl/sky130hd.cdl $out_dir/6_final.cdl
extract_parasitics -ext_model_file /app/pdk/rcx_patterns.rules
write_spef $out_dir/6_final.spef
read_spef $out_dir/6_final.spef
report_checks -path_delay min_max -format full_clock_expanded -group_path_count 5 > $out_dir/timing.rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators > $out_dir/drv.rpt
report_worst_slack -max
report_worst_slack -min
report_design_area
