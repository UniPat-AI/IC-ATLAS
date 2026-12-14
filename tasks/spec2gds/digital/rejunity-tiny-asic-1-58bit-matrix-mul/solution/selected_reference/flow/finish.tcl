source /app/flow/repair_route_antennas.tcl
filler_placement $::env(FILL_CELLS)
global_connect
check_placement -verbose
check_antennas -report_file /app/out/antenna.rpt
check_power_grid -net VDD -error_file /app/out/vdd_errors.rpt
check_power_grid -net VSS -error_file /app/out/vss_errors.rpt
if {![design_is_routed -verbose]} {error "Design is not fully routed"}
write_db /app/out/6_final.odb
write_def /app/out/6_final.def
write_verilog /app/out/6_final.v
write_cdl -masters /app/pdk/cdl/sky130hd.cdl /app/out/6_final.cdl
extract_parasitics -ext_model_file $::env(RCX_RULES)
write_spef /app/out/6_final.spef
read_spef /app/out/6_final.spef
report_checks -path_delay max -format full_clock_expanded -digits 4 > /app/out/setup.rpt
report_checks -path_delay min -format full_clock_expanded -digits 4 > /app/out/hold.rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators > /app/out/drv.rpt
report_design_area
report_worst_slack -max
report_worst_slack -min
report_power
