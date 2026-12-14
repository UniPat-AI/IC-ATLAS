source /app/pdk/setup.tcl
proc option {name default} {
    if {[info exists ::env($name)]} { return $::env($name) }
    return $default
}
set result [option RESULT_DIR /app/out]
set netlist [option NETLIST $result/1_synth.v]
file mkdir $result
set_thread_count [option THREADS 4]
edb_read_lefs
edb_read_libs
if {[info exists ::env(PLACED_DB)]} {
    read_db $::env(PLACED_DB)
} else {
    read_verilog $netlist
    link_design jpeg_encoder
    remove_buffers
}
source /app/flow/compatible_cells.tcl
read_sdc /app/constraint.sdc
if {[info exists ::env(SETUP_PERIOD)]} {
    create_clock -name core_clock -period $::env(SETUP_PERIOD) [get_ports clk]
}
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)
set_dont_use $incompatible_cells
if {![info exists ::env(PLACED_DB)]} {
initialize_floorplan -utilization [option UTILIZATION 30] -aspect_ratio 1 -core_space 12 -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
place_pins -hor_layers met3 -ver_layers met2
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen
repair_tie_fanout -separation 0 sky130_fd_sc_hd__conb_1/HI
repair_tie_fanout -separation 0 sky130_fd_sc_hd__conb_1/LO
set_placement_padding -global -left 1 -right 1
set placement_args [list -density [option DENSITY 0.50] -pad_left 1 -pad_right 1]
if {[option TIMING_DRIVEN 0]} { lappend placement_args -timing_driven }
global_placement {*}$placement_args
if {[option CLONE_CONTROLS 0]} { source /app/flow/clone_controls.tcl }
estimate_parasitics -placement
repair_design -slew_margin 15 -cap_margin 15
if {[info exists ::env(SETUP_PERIOD)]} {
    repair_timing -setup -repair_tns 100 -max_passes 20 -skip_buffer_removal
}
detailed_placement
check_placement -verbose
write_db $result/3_place.odb
}
if {[option PLACE_ONLY 0]} { exit }
if {[info exists ::env(CTS_SETUP_PERIOD)]} {
    create_clock -name core_clock -period $::env(CTS_SETUP_PERIOD) [get_ports clk]
}
set cts_args [list -buf_list [option CTS_BUFFERS {sky130_fd_sc_hd__clkbuf_2 sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8}] -root_buf [option CTS_ROOT sky130_fd_sc_hd__clkbuf_8] -sink_clustering_enable -sink_clustering_size [option CTS_CLUSTER_SIZE 20] -sink_clustering_max_diameter [option CTS_CLUSTER_DIAMETER 50]]
if {![option CTS_DUMMY_LOAD 0]} { lappend cts_args -dont_use_dummy_load }
clock_tree_synthesis {*}$cts_args
repair_clock_nets
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_timing -hold -hold_margin 0.20 -allow_setup_violations -max_buffer_percent 30
detailed_placement
source $::env(PLATFORM_DIR)/fastroute.tcl
write_db $result/4_cts.odb
set_routing_layers -signal [option MIN_LAYER met1]-met5
set_global_routing_layer_adjustment met1 [option MET1_ADJUST 0.65]
global_route -congestion_iterations 50
estimate_parasitics -global_routing
repair_design -slew_margin 15 -cap_margin 15
if {[info exists ::env(SETUP_PERIOD)]} {
    repair_timing -setup -repair_tns 100 -max_passes 20 -skip_buffer_removal
}
repair_timing -hold -hold_margin 0.20 -allow_setup_violations -max_buffer_percent 30
detailed_placement
global_route -congestion_iterations 50
if {[option POSTROUTE_REPAIR 0]} {
    estimate_parasitics -global_routing
    repair_design -slew_margin 20 -cap_margin 20
    detailed_placement
    global_route -congestion_iterations 50
}
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin 20
global_connect
check_placement -verbose
write_db $result/5_global.odb
source /app/flow/finish.tcl
write_db $result/6_route.odb
filler_placement $::env(FILL_CELLS)
global_connect
write_db $result/6_final.odb
write_def $result/6_final.def
write_verilog $result/6_final.v
write_verilog -include_pwr_gnd $result/6_final_pg.v
write_cdl -masters /app/pdk/cdl/sky130hd.cdl $result/6_final.cdl
check_placement -verbose
check_antennas -report_file $result/antenna.rpt
check_power_grid -net VDD -error_file $result/vdd.rpt
check_power_grid -net VSS -error_file $result/vss.rpt
define_process_corner -ext_model_index 0 typical
extract_parasitics -ext_model_file $::env(RCX_RULES)
write_spef $result/6_final.spef
read_spef $result/6_final.spef
read_sdc /etc/ic_atlas/measure.sdc
set_propagated_clock [all_clocks]
report_checks -path_delay min_max -format full_clock_expanded -group_path_count 10 > $result/timing.rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators > $result/drv.rpt
report_design_area
report_worst_slack -max
report_worst_slack -min
report_power
