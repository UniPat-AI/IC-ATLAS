# /app/flow/flow.tcl -- OpenROAD place-and-route for lfsr_crc on sky130hd.
# Run: openroad -exit /app/flow/flow.tcl   (after yosys -c /app/flow/synth.tcl)
#
# Knobs (environment variables, defaults below):
#   NETLIST      synthesized netlist                (/app/out/1_synth.v)
#   OUT_DIR      output directory                   (/app/out)
#   CORE_W/CORE_H core size in um (die == core, no margin); if unset use CORE_UTIL
#   CORE_UTIL    target utilization when CORE_W unset (0.70)
#   PLACE_DENS   global placement density            (0.80)
#   DO_CTS       1 = run clock_tree_synthesis, 0 = clk port drives sinks directly (0)
#   SETUP_MARGIN repair_timing setup margin (ns)      (0.0)
#   SEED         placement/pin random seed           (1)
#   FLOW_SDC     constraints driving the flow        (/app/constraint.sdc)
#   MAX_ROUTE_LAYER top signal routing layer         (met3)
#   RST_BUF      buffer cell inserted on the rst net, or none (sky130_fd_sc_hd__buf_1)
#   GRT_ADJ      global-route capacity reduction (0.2)
#   PIN_ADJ      0 = disable global placement pin-density area adjustment (1)
#   RT_ARGS      extra repair_timing -setup arguments, e.g. "-skip_buffering" ()
#   IMPROVE_PL   1 = improve_placement (global swap) after legalization (0)
#   IPL_ARGS     extra improve_placement arguments, "+" separated ()
#   TD_GPL       1 = timing-driven global placement (keeps its buffers) (0)
#   HOLD_MARGIN  repair_timing hold margin (ns)       (0.05)
#   RECOVER_PWR  if set, repair_timing -recover_power <pct> after each setup repair ()
proc knob {name default} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $default
}
set netlist   [knob NETLIST /app/out/1_synth.v]
set out       [knob OUT_DIR /app/out]
set core_util [knob CORE_UTIL 0.70]
set dens      [knob PLACE_DENS 0.80]
set do_cts    [knob DO_CTS 0]
set seed      [knob SEED 1]
set threads   [knob THREADS 4]
set_thread_count $threads

source /app/pdk/setup.tcl
edb_read_lefs
edb_read_libs
read_verilog $netlist
link_design lfsr_crc
read_sdc [knob FLOW_SDC /app/constraint.sdc]
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)
set_dont_use {sky130_fd_sc_hd__lpflow_* sky130_fd_sc_hd__probe* sky130_fd_sc_hd__dlygate* sky130_fd_sc_hd__dlymetal*}

# ---------------- floorplan ----------------
if {[info exists ::env(CORE_W)]} {
  # die == core, snapped to whole sites (0.46) and rows (2.72)
  set w [expr {round($::env(CORE_W) / 0.46) * 0.46}]
  set h [expr {round($::env(CORE_H) / 2.72) * 2.72}]
  initialize_floorplan -site $::env(PLACE_SITE) -die_area "0 0 $w $h" -core_area "0 0 $w $h"
} else {
  initialize_floorplan -site $::env(PLACE_SITE) -utilization [expr {$core_util*100}] \
      -aspect_ratio [knob ASPECT 1.0] -core_space 0
}
source $::env(PLATFORM_DIR)/make_tracks.tcl
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

# Keep top/bottom (met2) pins away from the met1->met4 PDN via stacks that sit
# on the boundary rails under the met4 straps of the rail's net (bottom rail:
# VSS; top rail: VSS for an even row count, VDD for an odd one).  Taken from
# the PDN vias that touch the die edge: +-1.6 um around each stack.
set die_w [expr {[[[ord::get_db_block] getDieArea] xMax] / 1000.0}]
set die_h [[[ord::get_db_block] getDieArea] yMax]
set edge_c {bottom {} top {}}
foreach nn {VSS VDD} {
  foreach sw [[[ord::get_db_block] findNet $nn] getSWires] {
    foreach sb [$sw getWires] {
      if {![$sb isVia]} continue
      set c [expr {([$sb xMin] + [$sb xMax]) / 2000.0}]
      if {[$sb yMin] <= 0} { dict lappend edge_c bottom $c }
      if {[$sb yMax] >= $die_h} { dict lappend edge_c top $c }
    }
  }
}
set pin_excl {}
foreach c [lsort -real -unique [concat {*}[dict values $edge_c]]] {
  set lo [expr {max(0.0, $c - 1.6)}]; set hi [expr {min($die_w, $c + 1.6)}]
  if {$lo >= $hi} continue
  foreach e {bottom top} {
    if {[lsearch -real [dict get $edge_c $e] $c] >= 0} { lappend pin_excl -exclude $e:$lo-$hi }
  }
}
puts "FLOW pin exclusions: $pin_excl"
proc do_place_pins {args} {
  place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) \
      -corner_avoidance 1.5 {*}$::pin_excl {*}$args
}
# initial pin placement, refined after global placement
do_place_pins -random -random_seed $seed

# The reset only feeds the per-bit NOR in front of each D pin (plus the ICG),
# a path shorter than the ICG clock insertion delay: give it one buffer up
# front so hold is met by construction instead of by late delay cells.
set rst_buf [knob RST_BUF sky130_fd_sc_hd__buf_1]
if {$rst_buf ne "none"} {
  insert_buffer -buffer_cell $rst_buf -net rst -buffer_name rst_buf
}

# Legalize; at high utilization the default negotiation legalizer can leave
# overlaps, so fall back to the other legalizers until check_placement passes.
proc legalize {} {
  foreach opts {{} {-abacus} {-use_diamond_legalizer} {-max_displacement 2000}} {
    if {[catch {detailed_placement {*}$opts} msg]} { puts "FLOW legalize: '$opts' failed: $msg"; continue }
    if {![catch {check_placement}]} {
      if {[knob IMPROVE_PL 0]} { improve_placement -random_seed [knob SEED 1] {*}[string map {+ " "} [knob IPL_ARGS {}]]; check_placement }
      return
    }
    puts "FLOW legalize: retry after '$opts'"
  }
  error "legalization failed"
}

# ---------------- placement ----------------
global_placement -density $dens -skip_io -random_seed $seed {*}[expr {[knob PIN_ADJ 1] ? {} : {-disable_pin_density_adjust}}]
do_place_pins -min_distance 2 -min_distance_in_tracks
set gpl_args [list -density $dens -random_seed $seed]
if {![knob PIN_ADJ 1]} { lappend gpl_args -disable_pin_density_adjust }
if {[knob TD_GPL 0]} { lappend gpl_args -timing_driven }
global_placement {*}$gpl_args
estimate_parasitics -placement
repair_design
legalize
optimize_mirroring
if {$do_cts} {
  clock_tree_synthesis -root_buf sky130_fd_sc_hd__clkbuf_8 -buf_list {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8}
}
set_propagated_clock [all_clocks]
estimate_parasitics -placement
# (hitting -max_utilization raises RSZ-0025; keep what was repaired so far)
catch {repair_timing -setup -setup_margin [knob SETUP_MARGIN 0.0] {*}[knob RT_ARGS {}]} rt_msg
if {[knob RECOVER_PWR {}] ne {}} { repair_timing -recover_power [knob RECOVER_PWR {}] }
repair_timing -hold -hold_margin [knob HOLD_MARGIN 0.05]
legalize
check_placement -verbose

# ---------------- routing ----------------
source $::env(PLATFORM_DIR)/fastroute.tcl
set max_layer [knob MAX_ROUTE_LAYER met3]
set_routing_layers -signal met1-$max_layer -clock met1-$max_layer
set_global_routing_layer_adjustment met1-$max_layer [knob GRT_ADJ 0.2]
global_route -congestion_iterations 50
estimate_parasitics -global_routing
catch {repair_timing -setup -setup_margin [knob SETUP_MARGIN 0.0] {*}[knob RT_ARGS {}]} rt_msg
if {[knob RECOVER_PWR {}] ne {}} { repair_timing -recover_power [knob RECOVER_PWR {}] }
repair_timing -hold -hold_margin [knob HOLD_MARGIN 0.05]
legalize
global_route -start_incremental
global_route -end_incremental
detailed_route -droute_end_iter [knob DRT_ITERS 64] -or_seed $seed -verbose [knob DRT_VERBOSE 0] -output_drc $out/5_route_drc.rpt
filler_placement $::env(FILL_CELLS)
check_placement
# connect supply pins of every cell added after pdngen (buffers, fillers)
global_connect

# Cover every top-level pin shape with drawn metal of its own net so the
# GDS label sits on routed metal (pin datatype alone is not drawn metal).
set block [ord::get_db_block]
foreach bt [$block getBTerms] {
  set net [$bt getNet]
  if {[$net getSigType] ne "SIGNAL"} { continue }
  foreach bp [$bt getBPins] {
    foreach box [$bp getBoxes] {
      set sw [odb::dbSWire_create $net ROUTED]
      odb::dbSBox_create $sw [$box getTechLayer] [$box xMin] [$box yMin] [$box xMax] [$box yMax] STRIPE
    }
  }
}

extract_parasitics -ext_model_file $::env(RCX_RULES)
write_spef $out/6_final.spef
read_spef $out/6_final.spef
report_checks -path_delay max -digits 3
report_checks -path_delay min -digits 3
puts "FLOW worst_setup_slack [sta::worst_slack -max] worst_hold_slack [sta::worst_slack -min]"
report_design_area
write_db $out/6_final.odb
write_def $out/6_final.def
write_verilog $out/6_final.v
