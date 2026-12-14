# /app/flow/flow.tcl — OpenROAD place-and-route for siphash on sky130hd.
# Run: openroad -exit /app/flow/flow.tcl
source /app/pdk/setup.tcl
source /app/flow/common.tcl

proc envd {name def} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $def
}

set NETLIST  [envd FLOW_NETLIST /app/out/1_synth.v]
set OUTDIR   [envd FLOW_OUT /app/out]
set UTIL     [envd FLOW_UTIL 40]
set DENSITY  [envd FLOW_DENSITY 0.55]
set THREADS  [envd FLOW_THREADS 8]
set HOLD_M   [envd FLOW_HOLD_MARGIN 0.05]
set SETUP_M  [envd FLOW_SETUP_MARGIN 0.0]
set DO_RSZ   [envd FLOW_REPAIR_SETUP 1]
set SLEW_M   [envd FLOW_SLEW_MARGIN 25]
set CAP_M    [envd FLOW_CAP_MARGIN 25]
set RT_ARGS  [envd FLOW_RT_ARGS -skip_last_gasp]
set PLATFORM_DIR $::env(PLATFORM_DIR)
file mkdir $OUTDIR

set_thread_count $THREADS

edb_read_lefs
edb_read_libs
read_verilog $NETLIST
link_design siphash
read_sdc [envd FLOW_SDC /app/constraint.sdc]
source $PLATFORM_DIR/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)

# ------------------------------------------------------------------ floorplan
initialize_floorplan -utilization $UTIL -aspect_ratio 1 -core_space 2 \
  -site $::env(PLACE_SITE)
source $PLATFORM_DIR/make_tracks.tcl
# keep the explicit clock-gate output drivers (u_cgbuf) through buffer removal
set cgb [concat [get_cells -hier *u_cgbuf*] [get_cells -hier *u_rstdly*]]
if {[llength $cgb]} { set_dont_touch $cgb }
remove_buffers
# bus pins of the combinational read path (addr -> read_data) kept together
set PINREG [envd FLOW_PINREG left:40-250]
if {$PINREG ne ""} {
  set pn {cs we}
  for {set i 0} {$i < 8} {incr i} { lappend pn "addr\[$i\]" }
  for {set i 0} {$i < 32} {incr i} { lappend pn "read_data\[$i\]" }
  set_io_pin_constraint -pin_names $pn -region $PINREG
}
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V)
source $PLATFORM_DIR/tapcell.tcl
source $PLATFORM_DIR/pdn.tcl
pdngen

# ------------------------------------------------------------------ placement
# one free site right of every cell eases met1 pin access in detailed routing
set_placement_padding -global -right [envd FLOW_PAD 1]
global_placement -density $DENSITY -pad_left 0 -pad_right 0
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V)
global_placement -density $DENSITY -pad_left 0 -pad_right 0 -incremental -timing_driven -routability_driven
estimate_parasitics -placement
repair_design -slew_margin $SLEW_M -cap_margin $CAP_M
detailed_placement
optimize_mirroring
write_db $OUTDIR/3_place.odb
if {[envd FLOW_STOP_PLACE 0]} { exit }

# ------------------------------------------------------------------ CTS
# No clock tree by default: the root net (clk -> 13 ICGs + 4 status flops) is
# small enough to be driven straight from the clk port, and each gated net is
# driven directly by its dlclkp. FLOW_CTS=1 restores a buffered root tree
# (no insertion-delay balancing, no dummy loads).
set DO_CTS [envd FLOW_CTS 0]
if {$DO_CTS} {
clock_tree_synthesis -root_buf sky130_fd_sc_hd__clkbuf_8 -clk_nets clk \
  -buf_list {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8} {*}[envd FLOW_CTS_ARGS "-no_insertion_delay -dont_use_dummy_load"]
}
set_propagated_clock [all_clocks]
estimate_parasitics -placement
if {$DO_CTS} { repair_clock_nets }
detailed_placement
estimate_parasitics -placement
repair_design -slew_margin $SLEW_M -cap_margin $CAP_M
if {$DO_RSZ} {
  repair_timing -setup -setup_margin $SETUP_M {*}$RT_ARGS
}
repair_timing -hold -hold_margin $HOLD_M
detailed_placement
check_placement -verbose

# ------------------------------------------------------------------ global route
source $PLATFORM_DIR/fastroute.tcl
global_route -congestion_iterations 50 -allow_congestion
estimate_parasitics -global_routing
repair_design -slew_margin $SLEW_M -cap_margin $CAP_M
if {$DO_RSZ} {
  repair_timing -setup -setup_margin $SETUP_M {*}$RT_ARGS
}
repair_timing -hold -hold_margin $HOLD_M
detailed_placement
check_placement -verbose
global_route -congestion_iterations 50
# second electrical pass on the rerouted (post-placement-ECO) wiring
estimate_parasitics -global_routing
repair_design -slew_margin $SLEW_M -cap_margin $CAP_M
detailed_placement
global_route -congestion_iterations 50
repair_antennas -iterations 5 -ratio_margin 30
detailed_placement
check_placement -verbose
global_route -congestion_iterations 50
estimate_parasitics -global_routing
# dont_touch would also block connecting the buffers' supply pins
if {[llength $cgb]} { unset_dont_touch $cgb }
global_connect
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_worst_slack -max
report_worst_slack -min

# ------------------------------------------------------------------ detail route
write_db $OUTDIR/5_1_grt.odb
if {[envd FLOW_STOP_GRT 0]} { exit }

# detailed route + finishing run in a fresh OpenROAD process (no resizer
# parasitics callbacks attached to the database while routing)
exec openroad -exit /app/flow/route.tcl >@ stdout 2>@ stderr
