# Place, clock, route, and extract the synthesized accumulator.
source /app/pdk/setup.tcl
lappend ::env(DONT_USE_CELLS) sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a21oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21boi_4 sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a222oi_1
set_thread_count 4
edb_read_lefs
edb_read_libs
read_verilog /app/out/1_synth.v
link_design tt_um_rejunity_1_58bit
read_sdc /app/constraint.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)
initialize_floorplan -utilization 70 -aspect_ratio 1 -core_space 8 -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
place_pins -hor_layers met3 -ver_layers met2
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen -failed_via_report /app/out/pdn_vias.rpt
repair_tie_fanout sky130_fd_sc_hd__conb_1/HI
repair_tie_fanout sky130_fd_sc_hd__conb_1/LO
global_placement -density 0.80 -pad_left 0 -pad_right 0
estimate_parasitics -placement
repair_design -slew_margin 15 -cap_margin 15
detailed_placement
optimize_mirroring
check_placement -verbose
source /app/flow/protect_gates.tcl
source /app/flow/local_clock_buffers.tcl
clock_tree_synthesis -clk_nets {clk} -root_buf sky130_fd_sc_hd__clkbuf_8 -buf_list {sky130_fd_sc_hd__clkbuf_8} -sink_clustering_enable -sink_clustering_size 128 -sink_clustering_max_diameter 200 -dont_use_dummy_load -no_insertion_delay
set_propagated_clock [all_clocks]
repair_clock_nets
estimate_parasitics -placement
repair_timing -setup -setup_margin 0.2
repair_timing -hold -hold_margin 0.15 -allow_setup_violations
detailed_placement
source $::env(PLATFORM_DIR)/fastroute.tcl
global_route -guide_file /app/out/route.guide -congestion_iterations 50
estimate_parasitics -global_routing
repair_design -slew_margin 15 -cap_margin 15
repair_timing -setup -setup_margin 0.1
repair_timing -hold -hold_margin 0.15 -allow_setup_violations
detailed_placement
global_route -guide_file /app/out/route.guide -congestion_iterations 50
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin 50 -diode_only
global_route -guide_file /app/out/route.guide -congestion_iterations 50
write_db /app/out/5_global.odb
detailed_route -output_drc /app/out/route_drc.rpt -output_maze /app/out/route_maze.log
source /app/flow/finish.tcl
