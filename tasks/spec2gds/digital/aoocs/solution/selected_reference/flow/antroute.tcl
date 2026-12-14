# /app/flow/antroute.tcl -- second half of an antenna-repair pass (see
# antchk.tcl): buffer the recorded nets in 4_grt.odb and detail-route it.
source /app/pdk/setup.tcl

proc envd {name def} { expr {[info exists ::env($name)] ? $::env($name) : $def} }
set out  [envd FLOW_OUT /app/out]
set_thread_count [envd FLOW_THREADS 4]
source /app/flow/antfix.tcl

edb_read_libs
read_db $out/4_grt.odb
read_sdc /app/constraint.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
source $out/ant_todo.tcl
set antfix_id [expr {[envd ANT_PASS 0] * 100}]
global_route -start_incremental
set nbuf [ant_buffer_ports $nets]
global_route -end_incremental
if {$nbuf == 0} { repair_antennas -jumper_only }
write_db $out/4_grt.odb
detailed_route -output_drc $out/5_route_drc.rpt -droute_end_iter 64 -verbose 1
write_db $out/5_route.odb
