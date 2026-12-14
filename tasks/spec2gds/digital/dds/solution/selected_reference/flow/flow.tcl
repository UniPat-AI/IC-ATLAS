# /app/flow/flow.tcl -- OpenROAD place-and-route for sine_dds on sky130hd
# Run: openroad -exit /app/flow/flow.tcl
# Optional env knobs: NETLIST, OUT_DIR, CORE_UTIL, CORE_SPACE, ASPECT,
#                     PLACE_DENS, THREADS, CTS_ARGS,
#                     SDC, SAVE_PLACE, SKIP_CTS
source /app/pdk/setup.tcl
# cells whose layout/CDL do not match in the KLayout LVS deck
append ::env(DONT_USE_CELLS) " sky130_fd_sc_hd__a2111oi_2 sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a31o_4 sky130_fd_sc_hd__ha_4 sky130_fd_sc_hd__o2111a_4 sky130_fd_sc_hd__o211a_4 sky130_fd_sc_hd__o211ai_4"

proc envd {name def} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $def
}
set netlist    [envd NETLIST /app/out/1_synth.v]
set out        [envd OUT_DIR /app/out]
set core_util  [envd CORE_UTIL 77.5]
set core_space [envd CORE_SPACE 0]
set aspect     [envd ASPECT 1.0]
set place_dens [envd PLACE_DENS 0.8]
set threads    [envd THREADS 8]
set cts_args   [envd CTS_ARGS "-dont_use_dummy_load"]
set_thread_count $threads
file mkdir $out

edb_read_lefs
edb_read_libs
read_verilog $netlist
link_design sine_dds
read_sdc [envd SDC /app/constraint.sdc]
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)

# ---------------- floorplan ----------------
initialize_floorplan -utilization $core_util -aspect_ratio $aspect \
  -core_space $core_space -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V)
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

# ---------------- placement ----------------
global_placement -density $place_dens -timing_driven
# re-place pins near their logic, then refine placement
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V)
global_placement -density $place_dens -timing_driven -skip_initial_place
estimate_parasitics -placement
repair_design
detailed_placement
optimize_mirroring
estimate_parasitics -placement
repair_timing -setup
detailed_placement

# ---------------- CTS ----------------
if {[envd SAVE_PLACE 0]} { write_db $out/3_place.odb }
# leaf clock gates in the netlist drive every flop directly, so no clock tree
# is built by default (SKIP_CTS=0 builds one for netlists without them)
if {![envd SKIP_CTS 1]} {
  clock_tree_synthesis -root_buf sky130_fd_sc_hd__clkbuf_8 \
    -buf_list {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8} \
    -sink_clustering_enable {*}$cts_args
}
set_propagated_clock [all_clocks]
detailed_placement
estimate_parasitics -placement
repair_timing -setup -hold
detailed_placement
check_placement

# ---------------- routing ----------------
source $::env(PLATFORM_DIR)/fastroute.tcl
global_route -congestion_iterations 50 -allow_congestion
estimate_parasitics -global_routing
repair_design
repair_timing -setup -hold
detailed_placement
global_route -start_incremental
global_route -end_incremental
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3
detailed_placement
check_placement

set droute_args [list -output_drc $out/5_route_drc.rpt -droute_end_iter 64 -verbose 1]
detailed_route {*}$droute_args
# post-route antenna repair: diodes plus an incremental re-route of what moved
set iters 0
while {[check_antennas -report_file $out/5_antenna.rpt] && [incr iters] <= 5} {
  repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3 -ratio_margin 10
  detailed_route {*}$droute_args
}

# ---------------- finish ----------------
filler_placement $::env(FILL_CELLS)
check_placement
# instances added by repair/CTS/antenna steps need their supply pins tied
global_connect
write_db $out/6_final.odb
write_def $out/6_final.def
write_verilog $out/6_final.v
puts "FLOW DONE"
