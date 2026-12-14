# /app/flow/check.tcl -- self-check of the routed database against measure.sdc.
# Run: openroad -exit /app/flow/check.tcl   (CHK_ODB overrides the database)
source /app/pdk/setup.tcl
proc envor {n d} { if {[info exists ::env($n)] && $::env($n) ne ""} { return $::env($n) } ; return $d }
set odb [envor CHK_ODB /app/out/6_final.odb]
edb_read_libs
read_db $odb
read_sdc /etc/ic_atlas/measure.sdc
set_propagated_clock [all_clocks]
source $::env(PLATFORM_DIR)/setRC.tcl
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $::env(RCX_RULES)
file mkdir /app/work/chk
set spef [envor CHK_SPEF /app/work/chk/[file tail [file rootname $odb]]_chk.spef]
write_spef $spef
read_spef $spef

set block [ord::get_db_block]
set die [$block getDieArea]
set w [expr {([$die xMax] - [$die xMin]) / 1000.0}]
set h [expr {([$die yMax] - [$die yMin]) / 1000.0}]
puts "CHK die ${w} x ${h} = [expr {$w * $h}] um^2"
report_design_area
set wns [sta::worst_slack -max]
set hold [sta::worst_slack -min]
puts "CHK wns $wns  effCP [expr {25.9 - $wns}]"
puts "CHK worst_hold $hold"
report_tns
report_checks -path_delay max -format full_clock_expanded -digits 3
report_checks -path_delay min -digits 3
report_check_types -max_slew -max_capacitance -max_fanout -violators
puts "CHK slew_viol [sta::max_slew_violation_count] cap_viol [sta::max_capacitance_violation_count] fanout_viol [sta::max_fanout_violation_count]"
check_antennas
puts "CHK routed [design_is_routed]"
check_placement
report_power
