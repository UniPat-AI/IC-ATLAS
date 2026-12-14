# /app/flow/droute.tcl — detail routing, antenna clean-up, fillers, final write.
# Sourced by flow.tcl; standalone (resume from a global-routed DB):
#   ODB_IN=<dir>/5_1_grt.odb OUT_DIR=<dir> openroad -exit /app/flow/droute.tcl
if {![info exists out_dir]} {
  source /app/pdk/setup.tcl
  set out_dir $::env(OUT_DIR)
  set_thread_count [expr {[info exists ::env(NTHREADS)] ? $::env(NTHREADS) : 24}]
  read_db $::env(ODB_IN)
  edb_read_libs
  read_sdc $out_dir/flow.sdc
  source $::env(PLATFORM_DIR)/setRC.tcl
  set_propagated_clock [all_clocks]
  source $::env(PLATFORM_DIR)/fastroute.tcl
}
detailed_route -output_drc $out_dir/5_route_drc.rpt -droute_end_iter 64 \
  -verbose 1
# Antenna clean-up after detailed routing (diode insertion + incremental reroute).
set ant_iter 0
while {[check_antennas] > 0 && $ant_iter < 4} {
  repair_antennas sky130_fd_sc_hd__diode_2 -iterations 1
  detailed_route -output_drc $out_dir/5_route_drc.rpt -droute_end_iter 64 -verbose 1
  incr ant_iter
}
# fillers last (as in ORFS): they carry only the power rails
filler_placement $::env(FILL_CELLS)
check_placement

# power pins of cells inserted after pdngen (diodes, fillers) -> VDD/VSS
global_connect

# ---------------------------------------------------------------- finish
write_db $out_dir/6_final.odb
write_def $out_dir/6_final.def
write_verilog $out_dir/6_final.v
puts "\[flow\] wrote $out_dir/6_final.odb"
