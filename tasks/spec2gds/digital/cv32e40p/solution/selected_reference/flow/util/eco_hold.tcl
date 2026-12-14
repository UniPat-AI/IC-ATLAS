# eco_hold.tcl : post-route hold ECO on a finished run.
# IN=<odb> OUT=<dir> HOLD_MARGIN=0.12 openroad -exit eco_hold.tcl
source /app/pdk/setup.tcl
source /app/flow/common.tcl
source /app/flow/pinfix.tcl
set out $::env(OUT)
read_db $::env(IN)
edb_read_libs
read_sdc /app/constraint.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)
set_propagated_clock [all_clocks]
set_thread_count 16
remove_fillers
source $::env(PLATFORM_DIR)/fastroute.tcl
global_route -congestion_iterations 100
estimate_parasitics -global_routing
report_worst_slack -max
report_worst_slack -min
global_route -start_incremental
repair_timing -hold -hold_margin $::env(HOLD_MARGIN)
detailed_placement
global_route -end_incremental -congestion_iterations 100
check_placement
estimate_parasitics -global_routing
report_worst_slack -max
report_worst_slack -min
set drt_args [list -droute_end_iter 64 -output_drc $out/5_route_drc.rpt -verbose 1]
detailed_route {*}$drt_args
set ant_iter 0
while {[check_antennas] && $ant_iter < 5} {
  repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3
  detailed_route {*}$drt_args
  incr ant_iter
}
cover_pins
check_antennas -report_file $out/antenna.rpt
filler_placement $::env(FILL_CELLS)
check_placement
name_port_nets
global_connect
write_db  $out/6_final.odb
write_def $out/6_final.def
write_verilog $out/6_final.v
write_verilog -include_pwr_gnd $out/6_final_pg.v
