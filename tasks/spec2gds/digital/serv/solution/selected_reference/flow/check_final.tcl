source /app/pdk/setup.tcl
set out_dir /app/out
if {[info exists ::env(EDB_OUT_DIR)]} { set out_dir $::env(EDB_OUT_DIR) }
set_thread_count 4
edb_read_libs
read_db $out_dir/6_final.odb
read_sdc /etc/ic_atlas/measure.sdc
source /app/pdk/setRC.tcl
set_propagated_clock [all_clocks]
if {![design_is_routed -verbose]} { error "Incomplete routing" }
check_placement -verbose
if {[check_antennas -report_file $out_dir/final_antenna.rpt] != 0} { error "Antenna violations" }
check_power_grid -net VDD -error_file $out_dir/vdd_errors.rpt
check_power_grid -net VSS -error_file $out_dir/vss_errors.rpt
extract_parasitics -ext_model_file /app/pdk/rcx_patterns.rules
write_spef $out_dir/6_final.spef
read_spef $out_dir/6_final.spef
write_def $out_dir/6_final.def
write_verilog -include_pwr_gnd $out_dir/6_final.v
write_verilog $out_dir/6_final_sim.v
write_cdl -masters /app/pdk/cdl/sky130hd.cdl $out_dir/6_final.cdl
report_design_area
report_checks -path_delay max -group_path_count 5 -format full_clock_expanded > $out_dir/final_setup.rpt
report_checks -path_delay min -group_path_count 5 -format full_clock_expanded > $out_dir/final_hold.rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators > $out_dir/final_drv.rpt
report_worst_slack -max
report_worst_slack -min
report_power
