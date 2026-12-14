source /app/pdk/setup.tcl
set result /app/out
if {[info exists ::env(RESULT_DIR)]} { set result $::env(RESULT_DIR) }
set_thread_count 4
edb_read_lefs
edb_read_libs
read_db $result/6_final.odb
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
check_placement -verbose
if {![design_is_routed -verbose]} { error "The final database is not fully routed" }
drt::check_drc -output_file $result/final_route_drc.rpt
if {[file size $result/final_route_drc.rpt] != 0} { error "Routing DRC markers remain in the reloaded database" }
set antennas [check_antennas -report_file $result/antenna.rpt]
puts "ANTENNA_RESULT $antennas"
if {$antennas != 0} { error "Antenna violations remain" }
check_power_grid -net VDD -error_file $result/vdd.rpt
check_power_grid -net VSS -error_file $result/vss.rpt
define_process_corner -ext_model_index 0 typical
extract_parasitics -ext_model_file $::env(RCX_RULES)
write_spef $result/6_final.spef
read_spef $result/6_final.spef
report_checks -path_delay min_max -format full_clock_expanded -group_path_count 10 -digits 6 > $result/timing.rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators -digits 12 > $result/drv.rpt
report_check_types -max_slew -max_capacitance -max_fanout -digits 12 >> $result/drv.rpt
set slew_margin [sta::max_slew_check_slack]
set capacitance_margin [sta::max_capacitance_check_slack]
puts "ELECTRICAL_MARGINS slew=$slew_margin capacitance=$capacitance_margin"
set drv_file [open $result/drv.rpt r]
set drv_text [read $drv_file]
close $drv_file
if {[string match *VIOLATED* $drv_text]} { error "Electrical design-rule violations remain" }
if {$slew_margin < 0 || $capacitance_margin < 0} {
    error "Negative numerical electrical margin remains"
}
set hold [sta::worst_slack -min]
puts "HOLD_SLACK_SECONDS $hold"
if {$hold < 0.0} { error "Hold violations remain" }
report_design_area
report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
report_power
puts "PASS final ODB placement, routing, power-grid, antenna and hold checks"
