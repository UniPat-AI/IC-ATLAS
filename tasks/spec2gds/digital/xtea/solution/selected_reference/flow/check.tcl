# /app/flow/check.tcl -- self-check of a routed database, grader-style:
# RCX extraction + /etc/ic_atlas/measure.sdc timing, DRV, power.
# Run: ODB=/app/out/6_final.odb openroad -exit /app/flow/check.tcl
source /app/pdk/setup.tcl
set odb [expr {[info exists ::env(ODB)] ? $::env(ODB) : "/app/out/6_final.odb"}]
edb_read_libs
read_db $odb
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
extract_parasitics -ext_model_file $::env(RCX_RULES)
set spef /tmp/check_[pid].spef
write_spef $spef
read_spef $spef
set die [[ord::get_db_block] getDieArea]
set dx [expr {([$die xMax] - [$die xMin]) / 1000.0}]
set dy [expr {([$die yMax] - [$die yMin]) / 1000.0}]
puts [format "CHECK die %.2f x %.2f = %.1f um^2" $dx $dy [expr {$dx*$dy}]]
set wns [sta::worst_slack -max]
set hold [sta::worst_slack -min]
puts [format "CHECK setup_wns %.4f effCP %.4f hold_wns %.4f" $wns [expr {25.9 - $wns}] $hold]
report_check_types -max_slew -max_capacitance -max_fanout -violators
puts "CHECK drv slew [sta::max_slew_violation_count] cap [sta::max_capacitance_violation_count] fanout [sta::max_fanout_violation_count]"
report_power
report_checks -path_delay max -fields {fanout cap slew} -digits 3
report_checks -path_delay min -digits 3
check_antennas
puts "CHECK unrouted/placement:"
check_placement
file delete $spef
