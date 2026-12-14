source /app/pdk/setup.tcl
source /app/flow/settings.tcl
source /app/flow/cells.tcl
set out_dir /app/out
if {[info exists ::env(NANO_OUT)]} { set out_dir $::env(NANO_OUT) }
set ::env(NANO_OUT) $out_dir
set die_size 260
if {[info exists ::env(NANO_DIE)]} { set die_size $::env(NANO_DIE) }
set antenna_margin 0
if {[info exists ::env(NANO_ANT_MARGIN)]} { set antenna_margin $::env(NANO_ANT_MARGIN) }
set repair_margin [expr {$antenna_margin > 0 ? 20 : 10}]
set_thread_count 4
edb_read_lefs
edb_read_libs
read_verilog $out_dir/1_synth.v
link_design Nano_cpu
read_sdc /app/constraint.sdc
if {[info exists ::env(NANO_CLOCK_NS)]} {
    create_clock -name core_clock -period $::env(NANO_CLOCK_NS) [get_ports clk]
}
source /app/pdk/setRC.tcl
set_dont_use $nano_dont_use
set core_x [expr {floor(($die_size-5.0)/0.46)*0.46}]
set core_y [expr {floor(($die_size-4.0)/2.72)*2.72}]
set core_origin {5.52 5.44}
if {[info exists ::env(NANO_TRIM_MARGIN)] && $::env(NANO_TRIM_MARGIN)} {
    set core_origin {2.30 2.72}
    set core_x [expr {floor(($die_size-2.0)/0.46)*0.46}]
    set core_y [expr {floor(($die_size-2.0)/2.72)*2.72}]
}
if {[info exists ::env(NANO_TIGHT_CORE)] && $::env(NANO_TIGHT_CORE)} {
    set core_origin {0.92 1.36}
    set core_x [expr {floor(($die_size-0.92)/0.46)*0.46}]
    set core_y [expr {floor(($die_size-1.36)/2.72)*2.72+1.36}]
}
initialize_floorplan -die_area [list 0 0 $die_size $die_size] -core_area [concat $core_origin $core_x $core_y] -site $::env(PLACE_SITE)
source /app/pdk/make_tracks.tcl
place_pins -hor_layers met3 -ver_layers met2
source /app/pdk/tapcell.tcl
source /app/pdk/pdn.tcl
pdngen -failed_via_report $out_dir/pdn_failed.rpt
repair_tie_fanout sky130_fd_sc_hd__conb_1/HI
repair_tie_fanout sky130_fd_sc_hd__conb_1/LO
foreach inst [[ord::get_db_block] getInsts] {
    if {[[$inst getMaster] getName] == "sky130_fd_sc_hd__dlclkp_1"} {
        set gate_output [$inst findITerm GCLK]
        set loads [expr {[llength [[$gate_output getNet] getITerms]]-1}]
        if {$loads > 40} {
            replace_cell [$inst getName] sky130_fd_sc_hd__dlclkp_4
        } elseif {$loads > 20} {
            replace_cell [$inst getName] sky130_fd_sc_hd__dlclkp_2
        }
    }
}
if {[info exists ::env(NANO_NO_PORT_BUFFERS)] && $::env(NANO_NO_PORT_BUFFERS)} {
} elseif {[info exists ::env(NANO_PORT_BUFFER)]} {
    buffer_ports -inputs -buffer_cell $::env(NANO_PORT_BUFFER)
} else {
    buffer_ports -inputs
}
if {[info exists ::env(NANO_PAD)]} {
    set_placement_padding -global -left $::env(NANO_PAD) -right $::env(NANO_PAD)
}
set place_density 0.65
if {[info exists ::env(NANO_DENSITY)]} { set place_density $::env(NANO_DENSITY) }
global_placement -density $place_density -timing_driven -routability_driven -pad_left $::env(NANO_PAD) -pad_right $::env(NANO_PAD)
if {[info exists ::env(NANO_REFINE_PINS)] && $::env(NANO_REFINE_PINS)} {
    place_pins -hor_layers met3 -ver_layers met2 -annealing
}
estimate_parasitics -placement
repair_design -slew_margin $repair_margin -cap_margin $repair_margin
detailed_placement
check_placement -verbose
write_db $out_dir/3_place.odb
set cts_args {-root_buf sky130_fd_sc_hd__clkbuf_8 -buf_list {sky130_fd_sc_hd__clkbuf_2 sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8} -sink_clustering_enable -sink_clustering_max_diameter 50}
if {[info exists ::env(NANO_SMALL_CTS)] && $::env(NANO_SMALL_CTS)} {
    set cts_args {-root_buf sky130_fd_sc_hd__clkbuf_2 -buf_list {sky130_fd_sc_hd__clkbuf_2 sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8} -sink_clustering_enable -sink_clustering_max_diameter 75 -sink_clustering_size 32 -dont_use_dummy_load}
}
if {[info exists ::env(NANO_NO_NDR)] && $::env(NANO_NO_NDR)} {
    lappend cts_args -apply_ndr none
}
if {[info exists ::env(NANO_ROOT_CTS)] && $::env(NANO_ROOT_CTS)} {
    foreach inst [[ord::get_db_block] getInsts] {
        if {[string match "sky130_fd_sc_hd__dlclkp_*" [[$inst getMaster] getName]]} {
            set gate_output [$inst findITerm GCLK]
            cts::set_skip_clock_nets [$gate_output getNet]
        }
    }
}
cts::set_delay_buffer_derate 0
clock_tree_synthesis {*}$cts_args -no_insertion_delay
set_propagated_clock [all_clocks]
repair_clock_nets
detailed_placement
estimate_parasitics -placement
repair_timing -setup -max_passes 20
repair_timing -hold -hold_margin 0.15 -allow_setup_violations -max_buffer_percent 30
detailed_placement
global_connect
source /app/pdk/fastroute.tcl
if {[info exists ::env(NANO_ADJUST)]} {
    set_global_routing_layer_adjustment met1-met5 $::env(NANO_ADJUST)
}
if {[info exists ::env(NANO_HIGH_METAL)] && $::env(NANO_HIGH_METAL)} {
    foreach {layer adjustment} {met1 0.40 met2 0.20 met3 0.10 met4 0.05 met5 0.00} {
        set_global_routing_layer_adjustment $layer $adjustment
    }
}
global_route -congestion_iterations 50
estimate_parasitics -global_routing
repair_design -slew_margin $repair_margin -cap_margin $repair_margin
repair_timing -hold -hold_margin 0.15 -allow_setup_violations -max_buffer_percent 30
detailed_placement
global_route -congestion_iterations 50
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin $antenna_margin
check_placement -verbose
write_db $out_dir/5_global.odb
exec bash /app/tb/test_global.sh $out_dir
if {[info exists ::env(NANO_STOP_GLOBAL)] && $::env(NANO_STOP_GLOBAL)} { exit }
if {[info exists ::env(NANO_CLOCK_ADJUST)] && $::env(NANO_CLOCK_ADJUST)} {
    write_db $out_dir/5_initial.odb
    set openroad /OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
    exec $openroad -exit /app/flow/clock_stage.tcl > $out_dir/clock_stage.log 2>@1
    exec $openroad -exit /app/flow/route_stage.tcl > $out_dir/route.log 2>@1
    exit
}
source /app/flow/finish.tcl
