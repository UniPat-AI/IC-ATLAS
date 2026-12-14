source /app/pdk/setup.tcl
set result $::env(RESULT_DIR)
set_thread_count 4
edb_read_lefs
edb_read_libs
read_db $result/5_global.odb
read_sdc /app/constraint.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
source $::env(PLATFORM_DIR)/fastroute.tcl
set_global_routing_layer_adjustment met1 0.65
if {[info exists ::env(REGUIDE)] && $::env(REGUIDE)} {
    global_route -congestion_iterations 50
    write_db $result/5_global.odb
}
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
read_sdc /etc/ic_atlas/measure.sdc
set_propagated_clock [all_clocks]
report_checks -path_delay min_max -format full_clock_expanded -group_path_count 10 > $result/timing.rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators > $result/drv.rpt
report_design_area
report_worst_slack -max
report_worst_slack -min
report_power
