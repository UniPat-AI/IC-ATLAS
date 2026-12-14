source /app/pdk/setup.tcl
set_thread_count 4
set out_dir $::env(EDB_OUT_DIR)
file mkdir $out_dir
edb_read_libs
read_db $::env(EDB_BASE_OUT)/4_cts.odb
read_sdc /app/constraint.sdc
source /app/pdk/setRC.tcl
set_propagated_clock [all_clocks]
set_dont_use $::env(DONT_USE_CELLS)
set_dont_use {sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a21oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21boi_4 sky130_fd_sc_hd__a211oi_2 sky130_fd_sc_hd__a211oi_4}
set_placement_padding -global -left 1 -right 1
source /app/pdk/fastroute.tcl
set_global_routing_layer_adjustment met1 0.70
global_route -guide_file $out_dir/route.guide -congestion_iterations 50
estimate_parasitics -global_routing
repair_design -slew_margin 10 -cap_margin 10
repair_timing -hold -hold_margin 0.10 -allow_setup_violations -max_buffer_percent 30
detailed_placement
global_route -guide_file $out_dir/route.guide -congestion_iterations 50
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin 20
global_route -guide_file $out_dir/route.guide -congestion_iterations 50
write_db $out_dir/5_global.odb
detailed_route -output_drc $out_dir/route_drc.rpt -drc_report_iter_step 1 -droute_end_iter 40
for {set pass 0} {$pass < 3} {incr pass} {
    if {[check_antennas] == 0} { break }
    repair_antennas sky130_fd_sc_hd__diode_2 -iterations 1 -ratio_margin 20 -diode_only
    detailed_route -output_drc $out_dir/route_drc.rpt -drc_report_iter_step 1 -droute_end_iter 30
}
repair_pdn_vias -all
filler_placement $::env(FILL_CELLS)
global_connect
check_placement -verbose
check_antennas -report_file $out_dir/antenna.rpt
check_power_grid -net VDD
check_power_grid -net VSS
write_db $out_dir/6_final.odb
extract_parasitics -ext_model_file /app/pdk/rcx_patterns.rules
write_spef $out_dir/6_final.spef
report_design_area
report_checks -path_delay max -format full_clock_expanded > $out_dir/setup.rpt
report_checks -path_delay min -format full_clock_expanded > $out_dir/hold.rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators > $out_dir/drv.rpt
report_worst_slack -max
report_worst_slack -min
