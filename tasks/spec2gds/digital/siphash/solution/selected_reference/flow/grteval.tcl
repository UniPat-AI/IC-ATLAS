# quick pre-DRT estimate: area / power / slack on a GRT database (measure.sdc)
source /app/pdk/setup.tcl
edb_read_libs
read_db [expr {[info exists ::env(ODB)] ? $::env(ODB) : "/app/out/5_1_grt.odb"}]
read_sdc [expr {[info exists ::env(SDC)] ? $::env(SDC) : "/etc/ic_atlas/measure.sdc"}]
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
source $::env(PLATFORM_DIR)/fastroute.tcl
global_route -congestion_iterations 50
estimate_parasitics -global_routing
set a 0.0
foreach i [get_cells -hier *] {
  set m [get_lib_cell [get_property $i ref_name]]
  set n [get_property $i ref_name]
  if {[regexp {fill|tap|decap} $n]} continue
  set a [expr {$a + [get_property $m area]}]
}
set wns [sta::worst_slack -max]
puts [format "GRTEVAL area %.1f effCP %.3f whs %.3f" $a [expr {25.9 - $wns}] [sta::worst_slack -min]]
report_power
report_check_types -max_slew -max_capacitance -max_fanout -violators
