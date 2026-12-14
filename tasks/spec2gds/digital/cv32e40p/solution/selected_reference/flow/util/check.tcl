# signoff-style self check of a routed odb against the grading constraints.
# ODB=/app/out/6_final.odb [VCD=... VCD_SCOPE=tb/dut] openroad -exit check.tcl
source /app/pdk/setup.tcl
edb_read_libs
read_db [expr {[info exists ::env(ODB)] ? $::env(ODB) : "/app/out/6_final.odb"}]
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $::env(RCX_RULES)
set spf [expr {[info exists ::env(SPEF)] ? $::env(SPEF) : "/tmp/check.spef"}]
write_spef $spf
read_spef $spf

puts "\n=== timing"
report_worst_slack -max
report_worst_slack -min
report_tns
puts "effCP [expr {12.0 - min(0.0,[sta::worst_slack -max]) - max(0.0,[sta::worst_slack -max])}]"
report_checks -path_delay max -format end -group_path_count 5
report_checks -path_delay min -format end -group_path_count 3
puts "\n=== DRV"
report_check_types -max_slew -max_capacitance -max_fanout -violators
puts "max_slew_violations  [sta::max_slew_violation_count]"
puts "max_cap_violations   [sta::max_capacitance_violation_count]"
puts "max_fanout_violations [sta::max_fanout_violation_count]"
puts "\n=== placement / antenna"
check_placement
check_antennas
puts "\n=== area"
set a 0.0
foreach inst [[ord::get_db_block] getInsts] {
  set m [$inst getMaster]
  set n [$m getName]
  if {[string match "*fill*" $n] || [string match "*tapvpwrvgnd*" $n]} continue
  set a [expr {$a + [$m getWidth] * [$m getHeight] / 1e6}]
}
puts "placed_cell_area_excl_fill_tap $a"
report_design_area
puts "\n=== power"
if {[info exists ::env(VCD)]} { read_vcd -scope $::env(VCD_SCOPE) $::env(VCD) }
report_power
