source /app/pdk/setup.tcl
edb_read_libs
read_db /app/out/6_final.odb
check_placement -verbose
if {[check_antennas -report_file /app/out/antenna.rpt] != 0} {error "Antenna violations"}
check_power_grid -net VDD
check_power_grid -net VSS
if {![design_is_routed -verbose]} {error "Incomplete routing"}
puts "ODB physical checks passed"
read_sdc /etc/ic_atlas/measure.sdc
set_propagated_clock [all_clocks]
source /app/pdk/setRC.tcl
extract_parasitics -ext_model_file $::env(RCX_RULES)
write_spef /app/out/6_final.spef
read_spef /app/out/6_final.spef
report_design_area
set area 0.0
set counts [dict create]
foreach inst [[ord::get_db_block] getInsts] {
    set master [$inst getMaster]
    set type [$master getType]
    dict incr counts $type
    if {$type eq "CORE_SPACER" || $type eq "CORE_WELLTAP" || [string match "ENDCAP*" $type]} {continue}
    set area [expr {$area + double([$master getWidth])*[$master getHeight]/1e6}]
}
puts "Placed cell area excluding physical cells: $area um^2"
puts "Cell types: $counts"
report_worst_slack -max
report_worst_slack -min
report_check_types -max_slew -max_capacitance -max_fanout -violators > /app/out/drv.rpt
read_vcd -scope tb/dut /app/out/activity.vcd
report_activity_annotation
report_power
