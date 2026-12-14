# /app/flow/check_sta.tcl -- self-check of a routed odb against the grading SDC.
# Run: CHK_ODB=/app/out/6_final.odb openroad -exit /app/flow/check_sta.tcl
source /app/pdk/setup.tcl
set odb [expr {[info exists ::env(CHK_ODB)] ? $::env(CHK_ODB) : "/app/out/6_final.odb"}]
set_thread_count 16
read_db $odb
edb_read_libs
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
extract_parasitics -ext_model_file $::env(RCX_RULES)
set spef [file rootname $odb].chk.spef
write_spef $spef
read_spef $spef

set area 0.0
set n 0
foreach inst [[ord::get_db_block] getInsts] {
  set m [$inst getMaster]
  set name [$m getName]
  if { [regexp {fill|tap|endcap|decap} $name] } { continue }
  set area [expr {$area + [$m getWidth] * [$m getHeight] / 1e6}]
  incr n
}
set wns [sta::worst_slack -max]
set whs [sta::worst_slack -min]
puts [format "CHK cells=%d area=%.2f" $n $area]
puts [format "CHK wns=%.4f effCP=%.4f hold=%.4f" $wns [expr {8.0 - $wns}] $whs]
report_check_types -max_slew -max_capacitance -max_fanout -violators

check_antennas
check_placement -verbose
report_checks -path_delay max -format full_clock_expanded -digits 3
report_checks -path_delay min -digits 3
report_power
