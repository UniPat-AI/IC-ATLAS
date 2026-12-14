source /app/pdk/setup.tcl
set out_dir /app/out
if {[info exists ::env(NANO_OUT)]} { set out_dir $::env(NANO_OUT) }
set_thread_count 4
edb_read_libs
read_db $out_dir/6_final.odb
read_sdc /etc/ic_atlas/measure.sdc
source /app/pdk/setRC.tcl
set_propagated_clock [all_clocks]
check_placement -verbose
if {![design_is_routed -verbose]} { error "Incomplete routing" }
set antenna_count [check_antennas -report_file $out_dir/check_antenna.rpt]
if {$antenna_count != 0} { error "Antenna violations: $antenna_count" }
check_power_grid -net VDD -error_file $out_dir/check_vdd.rpt
check_power_grid -net VSS -error_file $out_dir/check_vss.rpt
set block [ord::get_db_block]
set die [$block getDieArea]
set dbu [$block getDbUnitsPerMicron]
puts "DIE_AREA_UM2 [expr {double([$die dx])*[$die dy]/($dbu*$dbu)}]"
set port_file [open $out_dir/port_nets.tsv w]
foreach bterm [$block getBTerms] {
    set net [$bterm getNet]
    puts $port_file "[$bterm getName]\t[$net getName]\t[llength [$net getITerms]]"
}
close $port_file
foreach inst [$block getInsts] {
    foreach iterm [$inst getITerms] {
        set type [[$iterm getMTerm] getSigType]
        if {$type == "POWER" || $type == "GROUND"} {
            set net [$iterm getNet]
            if {$net == "NULL"} { error "Unconnected supply on [$inst getName]" }
            set expected [expr {$type == "POWER" ? "VDD" : "VSS"}]
            if {[$net getName] != $expected} { error "Incorrect supply on [$inst getName]" }
        }
    }
}
extract_parasitics -ext_model_file /app/pdk/rcx_patterns.rules
write_spef $out_dir/check.spef
read_spef $out_dir/check.spef
report_checks -path_delay min_max -format full_clock_expanded -group_path_count 5 > $out_dir/check_timing.rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators > $out_dir/check_drv.rpt
report_worst_slack -max
report_worst_slack -min
report_design_area
report_power
set setup_slack [sta::worst_slack -max]
set hold_slack [sta::worst_slack -min]
set period [expr {30.0 - $setup_slack}]
if {![string is double -strict $period] || $period <= 0 || $period >= 1.0e6} {
    error "Invalid extracted period: $period"
}
if {$hold_slack < 0} { error "Hold violations: slack $hold_slack ns" }
set drv_file [open $out_dir/check_drv.rpt r]
set drv_report [read $drv_file]
close $drv_file
if {[string first "(VIOLATED)" $drv_report] >= 0} {
    error "Electrical violations in check_drv.rpt"
}
puts "EXTRACTED_PERIOD_NS $period"
puts "HOLD_SLACK_NS $hold_slack"
write_verilog $out_dir/check.v
write_def $out_dir/6_final.def
write_cdl -include_fillers -masters /app/pdk/cdl/sky130hd.cdl $out_dir/6_final.cdl
puts "SELF_CHECK_FINISHED"
