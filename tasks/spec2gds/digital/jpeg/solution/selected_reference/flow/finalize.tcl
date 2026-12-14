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
report_check_types -max_slew -max_capacitance -max_fanout -violators -digits 12 > $result/drv.rpt
# The filtered report can omit small negative margins.
report_check_types -max_slew -max_capacitance -max_fanout -digits 12 >> $result/drv.rpt
report_design_area
report_worst_slack -max
report_worst_slack -min
report_power
