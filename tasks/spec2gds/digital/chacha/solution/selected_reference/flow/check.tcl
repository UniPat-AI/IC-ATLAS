# /app/flow/check.tcl — self sign-off on a routed database.
#   ODB=/app/out/6_final.odb openroad -exit /app/flow/check.tcl
# RCX extraction -> STA under the fixed measurement SDC (/etc/ic_atlas/measure.sdc),
# hold / DRV / antenna / placement / routing checks, area and power reports.
source /app/pdk/setup.tcl
proc envd {name def} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $def
}
set odb [envd ODB /app/out/6_final.odb]
set_thread_count [envd NTHREADS 16]

read_db $odb
edb_read_libs
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]

define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $::env(RCX_RULES)
set spef [file rootname $odb].chk.spef
write_spef $spef
read_spef $spef

puts "=== CHECK: timing (measure.sdc, RCX) ==="
report_worst_slack -max
report_worst_slack -min
set wns [sta::worst_slack -max]
puts [format "CHECK effCP = %.4f ns (WNS %.4f)" [expr {12.0 - $wns}] $wns]
report_checks -path_delay max -format full_clock_expanded -digits 3
report_checks -path_delay min -digits 3
report_tns
puts "=== CHECK: DRV ==="
report_check_types -max_slew -max_capacitance -max_fanout -violators
puts "CHECK slew_viol   [sta::max_slew_violation_count]"
puts "CHECK cap_viol    [sta::max_capacitance_violation_count]"
puts "CHECK fanout_viol [sta::max_fanout_violation_count]"
puts "=== CHECK: antenna ==="
check_antennas -verbose
puts "=== CHECK: placement ==="
check_placement -verbose
puts "=== CHECK: area ==="
set a 0.0
set nphys 0
foreach inst [[ord::get_db_block] getInsts] {
  set m [$inst getMaster]
  set n [$m getName]
  if {[string match "*fill*" $n] || [string match "*tapvpwrvgnd*" $n]} {
    incr nphys
    continue
  }
  set a [expr {$a + [$m getWidth] * [$m getHeight] / 1.0e6}]
}
puts [format "CHECK cell_area = %.2f um^2 (excluded %d physical)" $a $nphys]
puts "=== CHECK: power ==="
report_power
