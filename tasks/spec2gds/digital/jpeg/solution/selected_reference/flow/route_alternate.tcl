source /app/pdk/setup.tcl
set_thread_count 4
edb_read_lefs
edb_read_libs
read_db /app/out/5_global.odb
read_sdc /app/constraint.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
set_dont_use $::env(DONT_USE_CELLS)
source $::env(PLATFORM_DIR)/fastroute.tcl
set_global_routing_layer_adjustment met1 0.65
global_route -congestion_iterations 50
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin 15
global_connect
write_db /app/alternate/5_global.odb
detailed_route -output_drc /app/alternate/route_drc.rpt -drc_report_iter_step 1 -droute_end_iter 50
write_db /app/alternate/6_route.odb
filler_placement $::env(FILL_CELLS)
global_connect
write_db /app/alternate/6_final.odb
write_def /app/alternate/6_final.def
write_verilog /app/alternate/6_final.v
write_verilog -include_pwr_gnd /app/alternate/6_final_pg.v
write_cdl -masters /app/pdk/cdl/sky130hd.cdl /app/alternate/6_final.cdl
check_placement -verbose
check_antennas -report_file /app/alternate/antenna.rpt
check_power_grid -net VDD -error_file /app/alternate/vdd.rpt
check_power_grid -net VSS -error_file /app/alternate/vss.rpt
define_process_corner -ext_model_index 0 typical
extract_parasitics -ext_model_file $::env(RCX_RULES)
write_spef /app/alternate/6_final.spef
read_sdc /etc/ic_atlas/measure.sdc
set_propagated_clock [all_clocks]
report_checks -path_delay min_max -format full_clock_expanded -group_path_count 10 > /app/alternate/timing.rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators > /app/alternate/drv.rpt
report_design_area
report_worst_slack -max
report_worst_slack -min
report_power
