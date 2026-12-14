# /app/flow/flow.tcl — OpenROAD place-and-route recipe for `chacha` on sky130hd.
#
# Run:  openroad -exit /app/flow/flow.tcl
#
# Environment knobs (all optional):
#   SYN_NETLIST   gate netlist from /app/flow/synth.tcl   (default /app/out/1_synth.v)
#   OUT_DIR       output directory                        (default /app/out)
#   CORE_UTIL     floorplan core utilisation, 0..1        (default 0.45)
#   GPL_DENSITY   global placement target density         (default CORE_UTIL+0.08)
#   SETUP_REPAIR  1 = run repair_timing -setup             (default 1)
#   SETUP_MARGIN  setup slack margin (ns) for repair        (default 0)
#   NTHREADS      thread count                            (default 24)
#   FLOW_PERIOD   clock period (ns) the optimiser targets  (default 8.0)
#   GPL_KEEP_RSZ  keep timing-driven GPL resizer changes below this overflow (default 0)
#   CTS_CLUSTER   CTS sink cluster size / CTS_DIAM max diameter (default 30 / 80)
#   STOP_AFTER    "grt" = stop after global route (exploration runs)

source /app/pdk/setup.tcl
set flow_dir [file dirname [file normalize [info script]]]

proc envd {name def} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $def
}

set netlist   [envd SYN_NETLIST /app/out/1_synth.v]
set out_dir   [envd OUT_DIR /app/out]
set util      [envd CORE_UTIL 0.45]
set gpl_dens  [envd GPL_DENSITY [expr {min(0.95, $util + 0.08)}]]
set do_setup  [envd SETUP_REPAIR 1]
set setup_mg  [envd SETUP_MARGIN 0]
set nthreads  [envd NTHREADS 24]
set flow_per  [envd FLOW_PERIOD 8.0]
set gpl_keep  [envd GPL_KEEP_RSZ 0]
set stop_after [envd STOP_AFTER ""]
file mkdir $out_dir
set_thread_count $nthreads

# ---------------------------------------------------------------- read / link
edb_read_lefs
edb_read_libs
read_verilog $netlist
link_design chacha
# The flow is driven by a tightened copy of /app/constraint.sdc: same 2.4 ns
# I/O delays, period FLOW_PERIOD, so that the optimiser works on the real
# critical paths (the 12 ns grading period has positive slack everywhere).
set f [open $out_dir/flow.sdc w]
puts $f "current_design chacha
create_clock -name core_clock -period $flow_per \[get_ports clk\]
set_input_delay  2.4 -clock core_clock \[get_ports {reset_n cs we addr\[*\] write_data\[*\]}\]
set_output_delay 2.4 -clock core_clock \[get_ports {read_data\[*\]}\]"
close $f
read_sdc $out_dir/flow.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
source [file join $flow_dir dont_use_extra.tcl]
set_dont_use [concat $::env(DONT_USE_CELLS) $extra_dont_use]

# ---------------------------------------------------------------- floorplan
initialize_floorplan -utilization [expr {$util * 100.0}] -aspect_ratio 1.0 -core_space 2.0 \
  -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
remove_buffers

source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

# ---------------------------------------------------------------- placement
global_placement -density $gpl_dens -pad_left 0 -pad_right 0 -skip_io
# Place IOs next to their logic, then refine.
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V)
global_placement -density $gpl_dens -pad_left 0 -pad_right 0 \
  -timing_driven -routability_driven -keep_resize_below_overflow $gpl_keep

estimate_parasitics -placement
repair_design -slew_margin 10 -cap_margin 10
repair_tie_fanout sky130_fd_sc_hd__conb_1/LO
repair_tie_fanout sky130_fd_sc_hd__conb_1/HI
detailed_placement
if {$do_setup} {
  estimate_parasitics -placement
  repair_timing -setup -setup_margin $setup_mg -sequence "unbuffer,sizeup,swap,buffer" \
    -skip_pin_swap
}
detailed_placement
improve_placement
optimize_mirroring
check_placement -verbose
write_db $out_dir/3_place.odb

# ---------------------------------------------------------------- CTS
# Large leaf clusters on clkbuf_8, no dummy balancing loads: ~1/4 of the
# default tree's buffer area and clock power at similar skew.
clock_tree_synthesis -sink_clustering_enable -repair_clock_nets -dont_use_dummy_load \
  -sink_clustering_size [envd CTS_CLUSTER 30] -sink_clustering_max_diameter [envd CTS_DIAM 80] \
  -sink_clustering_buffer sky130_fd_sc_hd__clkbuf_8 \
  -buf_list {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8 sky130_fd_sc_hd__clkbuf_16}
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_clock_nets
detailed_placement
estimate_parasitics -placement
repair_timing -hold -hold_margin 0.05
if {$do_setup} {
  repair_timing -setup -setup_margin $setup_mg -skip_pin_swap
}
detailed_placement
check_placement -verbose

# ---------------------------------------------------------------- global route
source $::env(PLATFORM_DIR)/fastroute.tcl
pin_access
global_route -congestion_iterations 50 -allow_congestion -verbose
# Post-route repair passes on global-route parasitics; routes of the touched
# nets are updated incrementally so that the final guides match what was timed.
proc grt_repair {setup hold} {
  global do_setup setup_mg
  estimate_parasitics -global_routing
  global_route -start_incremental
  repair_design -slew_margin 20 -cap_margin 20
  if {$hold} { repair_timing -hold -hold_margin 0.05 }
  if {$do_setup && $setup} { repair_timing -setup -setup_margin $setup_mg -skip_pin_swap }
  detailed_placement
  global_route -end_incremental -congestion_iterations 50 -allow_congestion
}
grt_repair 1 1
grt_repair 1 1
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5
detailed_placement
check_placement -verbose
write_db $out_dir/5_1_grt.odb
if {$stop_after eq "grt"} {
  # quick look under the grading constraints with global-route parasitics
  read_sdc /etc/ic_atlas/measure.sdc
  set_propagated_clock [all_clocks]
  estimate_parasitics -global_routing
  report_worst_slack -max
  report_worst_slack -min
  puts [format "GRT effCP %.3f" [expr {12.0 - [sta::worst_slack -max]}]]
  group_path -name REG2REG -from [all_registers] -to [all_registers]
  group_path -name READ -from [all_inputs] -to [all_outputs]
  foreach g {REG2REG READ} {
    set p [find_timing_paths -path_group $g -group_path_count 1]
    puts [format "GRT %s effCP %.3f" $g [expr {12.0 - [get_property [lindex $p 0] slack]}]]
  }
  report_design_area
  exit
}

# ---------------------------------------------------------------- detail route
source [file join $flow_dir droute.tcl]
