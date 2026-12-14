# /app/flow/antchk.tcl -- first half of an antenna-repair pass, run in a fresh
# process by flow.tcl.  Antenna violations of $FLOW_OUT/5_route.odb are buffered in the
# pre-detail-route DB $FLOW_OUT/4_grt.odb, which is then detail-routed from
# scratch by antroute.tcl (a second detailed_route on an already routed DB is
# unreliable: DRT-0218 in-session, DRT-1231 after a reload).  Writes
# ant_todo.tcl and exits 0, or exits 3 when there is nothing to repair.
source /app/pdk/setup.tcl

proc envd {name def} { expr {[info exists ::env($name)] ? $::env($name) : $def} }
set out  [envd FLOW_OUT /app/out]
set pass [envd ANT_PASS 0]
set_thread_count [envd FLOW_THREADS 4]
source /app/flow/antfix.tcl

edb_read_libs
read_db $out/5_route.odb
set nets [ant_violating_nets $out/antenna_$pass.rpt]
if {[llength $nets] == 0} { exit 3 }
# Same netlist before detailed routing: carry nets/pins over by name.
set f [open $out/ant_todo.tcl w]
puts $f [list set nets $nets]
puts $f [list set ant_viol_pins $ant_viol_pins]
close $f
exit 0
