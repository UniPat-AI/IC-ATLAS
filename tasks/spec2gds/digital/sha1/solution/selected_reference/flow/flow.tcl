# /app/flow/flow.tcl -- OpenROAD place-and-route for sha1 (sky130hd).
#
# Run:  openroad -exit /app/flow/flow.tcl
#       (openroad = /OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad)
#
# Inputs : netlist from /app/flow/synth.tcl (default /app/flow/res/sha1_syn.v)
#          /app/constraint.sdc (read unmodified; an optional overlay may tighten
#          the clock used to drive optimisation, see FLOW_CLK_PERIOD)
# Output : $FLOW_OUT/6_final.odb (+ .def, .v) -- default /app/out
#
# Env overrides (all optional):
#   FLOW_NETLIST      synthesized netlist
#   FLOW_OUT          output directory
#   FLOW_UTIL         core utilization (%)
#   FLOW_ASPECT       core aspect ratio
#   FLOW_DENSITY      global placement target density
#   FLOW_CLK_PERIOD   clock period (ns) used to drive optimisation (default 3.0;
#                     "" keeps the SDC value)
#   FLOW_SETUP_MARGIN repair_timing setup margin (ns)
#   FLOW_HOLD_MARGIN  repair_timing hold margin (ns)
#   FLOW_SEED         global placement random seed
#   FLOW_THREADS      thread count
#   FLOW_STOP         "grt": stop after global-route repair (exploration only)
#   FLOW_CTS_BUFS     clock buffer list for CTS
#   FLOW_CTS_ARGS     extra clock_tree_synthesis arguments
#   FLOW_CTS          1: run CTS from clk to the ICGs; 0 (default): no clock
#                     tree -- the clk port drives the ICGs directly and each
#                     ICG (dlclkp_4, <= 32 flops) is the leaf driver
#   FLOW_BUF_INPUTS   1: buffer_ports -inputs before repair_design (default 0)
#   FLOW_CTS_SKIP_GATED with FLOW_CTS=1: 1 (default) no CTS buffering below
#                     the ICGs

source /app/pdk/setup.tcl
source /app/flow/dont_use.tcl

proc envd { name default } {
  if { [info exists ::env($name)] && $::env($name) ne "" } { return $::env($name) }
  return $default
}

set netlist      [envd FLOW_NETLIST /app/flow/res/sha1_syn.v]
set out          [envd FLOW_OUT /app/out]
set util         [envd FLOW_UTIL 55]
set aspect       [envd FLOW_ASPECT 1.0]
set density      [envd FLOW_DENSITY 0.70]
set flow_clk_period [envd FLOW_CLK_PERIOD 3.0]
set setup_margin [envd FLOW_SETUP_MARGIN 0.0]
set hold_margin  [envd FLOW_HOLD_MARGIN 0.05]
set seed         [envd FLOW_SEED 1]
set threads      [envd FLOW_THREADS 16]
set stop         [envd FLOW_STOP ""]
set cts_extra    [envd FLOW_CTS_ARGS {-no_insertion_delay -dont_use_dummy_load -sink_clustering_size 30 -sink_clustering_max_diameter 80}]
set cts_skip_gated [envd FLOW_CTS_SKIP_GATED 1]
set cts_mode     [envd FLOW_CTS 0]
set buf_inputs   [envd FLOW_BUF_INPUTS 0]
set cts_bufs     [envd FLOW_CTS_BUFS {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8}]

file mkdir $out
set_thread_count $threads

# ---------------------------------------------------------------- read / link
edb_read_lefs
edb_read_libs
read_verilog $netlist
link_design sha1

proc apply_sdc {} {
  read_sdc /app/constraint.sdc
  # Overlay: optional tighter optimisation clock; reset_n is asynchronous.
  if { $::flow_clk_period ne "" } {
    set clk_port [get_ports clk]
    create_clock -name core_clock -period $::flow_clk_period $clk_port
    set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]
    set_input_delay  0.4 -clock core_clock $non_clock_inputs
    set_output_delay 0.4 -clock core_clock [all_outputs]
  }
  set_false_path -from [get_ports reset_n]
}
apply_sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)

# ------------------------------------------------------------------ floorplan
initialize_floorplan -utilization $util -aspect_ratio $aspect -core_space 2.0 \
  -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
source $::env(PLATFORM_DIR)/fastroute.tcl

remove_buffers
repair_tie_fanout -separation 0 sky130_fd_sc_hd__tt_025C_1v80/sky130_fd_sc_hd__conb_1/LO
repair_tie_fanout -separation 0 sky130_fd_sc_hd__tt_025C_1v80/sky130_fd_sc_hd__conb_1/HI

source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

# ------------------------------------------------------------------ placement
# Rough placement without IOs, place pins against it, then full placement.
global_placement -skip_io -density $density -random_seed $seed
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) \
  -min_distance 2 -min_distance_in_tracks
global_placement -density $density -random_seed $seed -timing_driven \
  -routability_driven
estimate_parasitics -placement

# The ports are ideal drivers: isolate them from their (large) fanout so the
# load is buffered instead of slowing the first gate with a huge wire.
if { $buf_inputs } { buffer_ports -inputs }
repair_design
repair_tie_fanout -separation 0 sky130_fd_sc_hd__tt_025C_1v80/sky130_fd_sc_hd__conb_1/LO
repair_tie_fanout -separation 0 sky130_fd_sc_hd__tt_025C_1v80/sky130_fd_sc_hd__conb_1/HI
detailed_placement
optimize_mirroring
estimate_parasitics -placement
repair_timing -setup -setup_margin $setup_margin -skip_pin_swap
detailed_placement

# ------------------------------------------------------------------------ CTS
repair_clock_inverters
if { $cts_skip_gated } {
  # The ICGs are the leaf drivers (<= 32 flops each): CTS only balances the
  # root tree to the ICGs, so every flop sits at the same buffer depth.
  set gated {}
  foreach pin [get_pins -of [get_cells -filter "ref_name =~ *dlclkp*"] -filter "direction == output"] {
    lappend gated [get_full_name [get_nets -of $pin]]
  }
  set_cts_config -skip_nets $gated
}
if { $cts_mode } {
  clock_tree_synthesis -sink_clustering_enable -repair_clock_nets \
    -buf_list $cts_bufs {*}$cts_extra
}
set_propagated_clock [all_clocks]
estimate_parasitics -placement
detailed_placement
estimate_parasitics -placement
repair_timing -setup -setup_margin $setup_margin
repair_timing -hold -hold_margin $hold_margin
detailed_placement
check_placement -verbose

# ------------------------------------------------------------- global route
pin_access
global_route -congestion_iterations 30 -congestion_report_file $out/congestion.rpt
estimate_parasitics -global_routing
repair_design
global_route -start_incremental
detailed_placement
global_route -end_incremental
estimate_parasitics -global_routing
repair_timing -setup -setup_margin $setup_margin
repair_timing -hold -hold_margin $hold_margin
global_route -start_incremental
detailed_placement
global_route -end_incremental
check_placement -verbose

proc report_stage { tag } {
  set a 0.0
  foreach inst [[ord::get_db_block] getInsts] {
    set m [$inst getMaster]
    if { [regexp {fill|tap} [$m getName]] } { continue }
    set a [expr {$a + [$m getWidth] * [$m getHeight] / 1e6}]
  }
  puts [format "STAGE %s area=%.1f wns=%.3f hold=%.3f" $tag $a \
    [sta::worst_slack -max] [sta::worst_slack -min]]
}
report_stage grt
if { $stop eq "grt" } {
  write_verilog $out/grt.v
  report_checks -path_delay max -format full_clock_expanded -digits 3
  report_power
  exit
}

repair_antennas -iterations 5
check_placement -verbose

# ------------------------------------------------------------ detailed route
detailed_route -output_drc $out/route_drc.rpt -droute_end_iter 64 -verbose 1
set ant_iter 0
while { [check_antennas] && $ant_iter < 5 } {
  repair_antennas
  detailed_route -output_drc $out/route_drc.rpt -droute_end_iter 64 -verbose 1
  incr ant_iter
}
check_antennas -report_file $out/antennas.rpt
if { ![design_is_routed] } {
  error "Design has unrouted nets."
}

# --------------------------------------------------------------------- finish
filler_placement $::env(FILL_CELLS)
check_placement -verbose
# Cells inserted after the PDN step (buffers, CTS, hold, diodes, fillers)
# still need their supply pins tied to VDD/VSS.
global_connect

write_db $out/6_final.odb
write_def $out/6_final.def
write_verilog $out/6_final.v

# Self report with extracted parasitics.
extract_parasitics -ext_model_file $::env(RCX_RULES)
report_design_area
report_worst_slack -max
report_worst_slack -min
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_power
