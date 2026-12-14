# Single-clock sky130hd physical implementation.
# The compact core uses one directly routed primary clock net.

source /app/pdk/setup.tcl
set out_dir /app/out
if {[info exists ::env(EDB_OUT_DIR)]} { set out_dir $::env(EDB_OUT_DIR) }
file mkdir $out_dir
set utilization 55
set density 0.70
set padding 0
set cts_diameter 50
set cts_size 8
set clock_root sky130_fd_sc_hd__clkbuf_16
set clock_bufs {sky130_fd_sc_hd__clkbuf_2 sky130_fd_sc_hd__clkbuf_4}
set hold_margin 0.10
set target_sdc /app/constraint.sdc
set pdn_script /app/pdk/pdn.tcl
foreach {variable environment} {utilization EDB_UTILIZATION density EDB_DENSITY padding EDB_PADDING cts_diameter EDB_CTS_DIAMETER cts_size EDB_CTS_SIZE clock_root EDB_CLOCK_ROOT clock_bufs EDB_CLOCK_BUFS hold_margin EDB_HOLD_MARGIN target_sdc EDB_SDC pdn_script EDB_PDN_SCRIPT} {
    if {[info exists ::env($environment)]} { set $variable $::env($environment) }
}
set_thread_count 4
edb_read_lefs
edb_read_libs
read_verilog $out_dir/1_synth.v
link_design serv_synth_wrapper
read_sdc $target_sdc
set_dont_use $::env(DONT_USE_CELLS)
set_dont_use {sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a21oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21boi_4 sky130_fd_sc_hd__a211oi_2 sky130_fd_sc_hd__a211oi_4}
set_dont_use {sky130_fd_sc_hd__a2111oi_2 sky130_fd_sc_hd__a2111oi_4}
source /app/pdk/setRC.tcl

initialize_floorplan -utilization $utilization -aspect_ratio 1 -core_space 8 -site $::env(PLACE_SITE)
source /app/pdk/make_tracks.tcl
place_pins -hor_layers met3 -ver_layers met2
tapcell -distance 14 -tapcell_master $::env(TAP_CELL_NAME) -endcap_master $::env(TAP_CELL_NAME)
source $pdn_script
pdngen
check_power_grid -net VDD
check_power_grid -net VSS
set_placement_padding -global -left $padding -right $padding
global_placement -density $density -timing_driven -routability_driven
place_pins -hor_layers met3 -ver_layers met2
global_placement -incremental -density $density -timing_driven
estimate_parasitics -placement
repair_design -slew_margin 15 -cap_margin 15
repair_tie_fanout -separation 0 sky130_fd_sc_hd__conb_1/HI
repair_tie_fanout -separation 0 sky130_fd_sc_hd__conb_1/LO
detailed_placement
check_placement -verbose
write_db $out_dir/3_place.odb

# The compact core uses one directly routed primary clock net.
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_timing -setup -max_passes 5
repair_timing -hold -hold_margin $hold_margin -allow_setup_violations -max_buffer_percent 30
detailed_placement
global_connect
write_db $out_dir/4_cts.odb
if {[info exists ::env(EDB_STOP_AFTER_CTS)]} {
    report_design_area
    report_worst_slack -max
    report_worst_slack -min
    report_checks -path_delay max -format full_clock_expanded > $out_dir/cts_setup.rpt
    exit
}

source /app/pdk/fastroute.tcl
global_route -guide_file $out_dir/route.guide -congestion_iterations 50
estimate_parasitics -global_routing
repair_design -slew_margin 10 -cap_margin 10
repair_timing -setup -setup_margin 0.05 -max_passes 5
repair_timing -hold -hold_margin $hold_margin -allow_setup_violations -max_buffer_percent 30
detailed_placement
improve_placement -random_seed 1
optimize_mirroring
global_route -guide_file $out_dir/route.guide -congestion_iterations 50
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin 20
global_route -guide_file $out_dir/route.guide -congestion_iterations 50
detailed_route -output_drc $out_dir/route_drc.rpt -output_maze $out_dir/maze.log -droute_end_iter 40
for {set pass 0} {$pass < 3} {incr pass} {
    if {[check_antennas] == 0} { break }
    repair_antennas sky130_fd_sc_hd__diode_2 -iterations 1 -ratio_margin 20 -diode_only
    detailed_route -output_drc $out_dir/route_drc.rpt -droute_end_iter 30
}
repair_pdn_vias -all
filler_placement $::env(FILL_CELLS)
global_connect
check_placement -verbose
check_antennas -report_file $out_dir/antenna.rpt
check_power_grid -net VDD
check_power_grid -net VSS
write_db $out_dir/6_final.odb
write_def $out_dir/6_final.def
write_verilog -include_pwr_gnd $out_dir/6_final.v
write_cdl -masters /app/pdk/cdl/sky130hd.cdl $out_dir/6_final.cdl
extract_parasitics -ext_model_file /app/pdk/rcx_patterns.rules
write_spef $out_dir/6_final.spef
read_spef $out_dir/6_final.spef
report_design_area
report_checks -path_delay max -format full_clock_expanded > $out_dir/setup.rpt
report_checks -path_delay min -format full_clock_expanded > $out_dir/hold.rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators > $out_dir/drv.rpt
report_worst_slack -max
report_worst_slack -min
if {$out_dir eq "/app/out"} {
    exec python3 /app/flow/finish.py > $out_dir/finish_initial.log 2>@1
    exec /OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad -exit /app/flow/refine.tcl > $out_dir/refine.log 2>@1
}
