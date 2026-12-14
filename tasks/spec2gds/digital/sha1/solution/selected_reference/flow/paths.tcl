# paths.tcl -- worst slack per path class of a routed odb (CHK_ODB), using the
# spef written by check_sta.tcl.
source /app/pdk/setup.tcl
read_db $::env(CHK_ODB)
edb_read_libs
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
read_spef [file rootname $::env(CHK_ODB)].chk.spef
proc ws { args } {
  set p [find_timing_paths -path_delay max {*}$args -group_path_count 1]
  if { [llength $p] == 0 } { return "-" }
  set p [lindex $p 0]
  return [format "%.3f %s -> %s" [get_property $p slack] \
    [get_full_name [get_property $p startpoint]] [get_full_name [get_property $p endpoint]]]
}
puts "PATH reg2reg [ws -from [all_registers] -to [all_registers]]"
puts "PATH reg2out [ws -from [all_registers] -to [all_outputs]]"
puts "PATH in2reg  [ws -from [all_inputs] -to [all_registers]]"
puts "PATH in2out  [ws -from [all_inputs] -to [all_outputs]]"
if { [info exists ::env(CHK_DETAIL)] } {
  report_checks -path_delay max -from [all_registers] -to [all_registers] -format full_clock_expanded -digits 3
  report_checks -path_delay max -from [all_inputs] -to [all_registers] -format full_clock_expanded -digits 3
  report_checks -path_delay max -from [all_registers] -to [all_outputs] -format full_clock_expanded -digits 3 -fields {fanout cap}
  report_checks -path_delay max -from [all_inputs] -to [all_outputs] -format full_clock_expanded -digits 3 -fields {fanout cap}
}
