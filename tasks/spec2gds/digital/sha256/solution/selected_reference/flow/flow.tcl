# /app/flow/flow.tcl -- OpenROAD place-and-route for sha256 on sky130hd.
# Run: openroad -exit /app/flow/flow.tcl   (after yosys -c /app/flow/synth.tcl)
# Env knobs (defaults in brackets):
#   FLOW_NET  synthesized netlist          [/app/out/1_synth.v]
#   FLOW_OUT  output directory             [/app/out]
#   CORE_UTIL core utilization             [0.71]
#   CORE_AR   core aspect ratio (h/w)      [1.0]
#   CORE_MARGIN core-to-die spacing, um    [0]
#   PL_DENSITY global placement density    [0.5: GPL raises it to the
#              minimum feasible uniform density, the lowest-power placement]
#   FLOW_THREADS                           [32]
#   GRT_ADJ   global-route layer capacity adjustment [0.10]
#   ANT_MARGIN antenna ratio margin for the global-route repair [20]
#   FLOW_SDC  timing constraints           [/app/constraint.sdc]
source /app/pdk/setup.tcl
source /app/flow/lvs_dont_use.tcl

proc envor {n d} { if {[info exists ::env($n)] && $::env($n) ne ""} { return $::env($n) } ; return $d }
set net     [envor FLOW_NET /app/out/1_synth.v]
set outdir  [envor FLOW_OUT /app/out]
set util    [envor CORE_UTIL 0.71]
set ar      [envor CORE_AR 1.0]
set margin  [envor CORE_MARGIN 0]
set density [envor PL_DENSITY 0.5]
set threads [envor FLOW_THREADS 32]
set grt_adj [envor GRT_ADJ 0.10]
set ant_margin [envor ANT_MARGIN 20]
set sdc     [envor FLOW_SDC /app/constraint.sdc]
file mkdir $outdir
set_thread_count $threads

proc stage {msg} { puts "\n==== [clock format [clock seconds] -format %T] $msg" }

# ---------------------------------------------------------------- load
edb_read_lefs
edb_read_libs
read_verilog $net
link_design sha256
read_sdc $sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)
# low-power clock inverters are slow when sized up on the address decode
set_dont_use {sky130_fd_sc_hd__clkinvlp_*}

# ---------------------------------------------------------------- floorplan
stage floorplan
initialize_floorplan -utilization [expr {$util * 100.0}] -aspect_ratio $ar -core_space $margin \
  -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
source $::env(PLATFORM_DIR)/fastroute.tcl
set_global_routing_layer_adjustment $::env(MIN_ROUTING_LAYER)-$::env(MAX_ROUTING_LAYER) $grt_adj

set tielo [lindex $::env(TIELO_CELL_AND_PORT) 0]
set tlib  [get_name [get_property [lindex [get_lib_cell $tielo] 0] library]]
repair_tie_fanout -separation 0 $tlib/$tielo/[lindex $::env(TIELO_CELL_AND_PORT) 1]
repair_tie_fanout -separation 0 $tlib/$tielo/[lindex $::env(TIEHI_CELL_AND_PORT) 1]
remove_buffers

# With no core margin the top/bottom met1 rails can lie on the die edge; keep
# pins on those edges clear of the rail-to-met4 via stacks (pdn.tcl: met4
# stripes at offset 13.57, pitch 27.14 from the core origin).
set core_box [[ord::get_db_block] getCoreArea]
set cx0 [ord::dbu_to_microns [$core_box xMin]]
set cx1 [ord::dbu_to_microns [$core_box xMax]]
set pin_excl {}
for {set x [expr {$cx0 + 13.57}]} {$x < $cx1} {set x [expr {$x + 27.14}]} {
  foreach edge {bottom top} {
    lappend pin_excl -exclude $edge:[format %.2f [expr {$x - 1.5}]]-[format %.2f [expr {$x + 1.5}]]
  }
}
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) {*}$pin_excl
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

# ---------------------------------------------------------------- place
stage global_place
global_placement -density $density -pad_left 0 -pad_right 0 -skip_io
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) {*}$pin_excl
# keep_resize_below_overflow 0: timing-driven mode must not keep its buffers
global_placement -density $density -pad_left 0 -pad_right 0 \
  -timing_driven -routability_driven -keep_resize_below_overflow 0
estimate_parasitics -placement
stage repair_design
# margins: the signoff RC extraction sees more wire load than the estimates
repair_design -slew_margin 35 -cap_margin 35
detailed_placement
optimize_mirroring
check_placement

# ---------------------------------------------------------------- cts
stage cts
repair_clock_inverters
# small clock buffers, large leaf clusters, no NDR (NDR clock nets stall DRT)
clock_tree_synthesis -sink_clustering_enable -repair_clock_nets \
  -buf_list {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8} \
  -root_buf sky130_fd_sc_hd__clkbuf_8 -dont_use_dummy_load \
  -sink_clustering_size 30 -sink_clustering_max_diameter 80 -apply_ndr none
set_propagated_clock [all_clocks]
estimate_parasitics -placement
detailed_placement
estimate_parasitics -placement
repair_timing -setup -verbose
repair_timing -hold -verbose
detailed_placement
check_placement
write_db $outdir/4_cts.odb
report_checks -path_delay max -group_path_count 5 -format end
report_checks -path_delay max

# ---------------------------------------------------------------- global route
stage global_route
pin_access
global_route -congestion_iterations 30 -allow_congestion -verbose
estimate_parasitics -global_routing
repair_design -slew_margin 35 -cap_margin 35
global_route -start_incremental
detailed_placement
global_route -end_incremental
estimate_parasitics -global_routing
repair_timing -setup -verbose
repair_timing -hold -verbose
global_route -start_incremental
detailed_placement
global_route -end_incremental
repair_antennas -iterations 5 -ratio_margin $ant_margin
check_placement
estimate_parasitics -global_routing
report_worst_slack -max
report_worst_slack -min

# ---------------------------------------------------------------- detail route
stage detail_route
detailed_route -output_drc $outdir/5_route_drc.rpt -droute_end_iter 64 -verbose 1
set iter 0
while {[check_antennas] && $iter < 3} {
  repair_antennas
  detailed_route -output_drc $outdir/5_route_drc.rpt -droute_end_iter 64 -verbose 1
  incr iter
}
check_antennas -report_file $outdir/antenna.log
if {![design_is_routed]} { error "Design has unrouted nets." }

# ---------------------------------------------------------------- finish
stage finish
filler_placement $::env(FILL_CELLS)
check_placement
global_connect
write_db  $outdir/6_final.odb
write_def $outdir/6_final.def
set phys {}
foreach lib [[ord::get_db] getLibs] {
  foreach m [$lib getMasters] {
    if {[$m isFiller] || [$m getType] eq "CORE_WELLTAP" || [string match "*tapvpwrvgnd*" [$m getName]]} {
      lappend phys [$m getName]
    }
  }
}
write_verilog $outdir/6_final.v -remove_cells $phys
report_design_area
stage done
