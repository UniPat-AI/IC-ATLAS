# /app/flow/flow.tcl -- OpenROAD place-and-route for xtea on sky130hd.
# Run: openroad -exit /app/flow/flow.tcl
# Knobs (env, all optional):
#   FLOW_NETLIST  synthesized netlist          (default /app/out/xtea_synth.v)
#   FLOW_OUT      output directory             (default /app/out)
#   FP_UTIL       core utilization percent     FP_AR aspect ratio
#   FP_MARGIN     core-to-die spacing x (um)   FP_MARGIN_Y  spacing y (um)
#   PL_DENS       global placement density     PL_PINADJ    GPL pin density adjust
#   FLOW_SEED     global placement random seed
#   CTS_BUFS      CTS buffer list            CTS_ROOT root buffer
#   CTS_ARGS      extra clock_tree_synthesis options
#   CTS_MODE      cts (TritonCTS) | icg (clock gates drive banks directly)
#   ICG_CELL      clock-gate cell used with CTS_MODE=icg
#   PL_TD         timing-driven global placement (1/0)
#   FLOW_SDC      timing constraints           (default /app/constraint.sdc)
#   PIN_EXCLUDE   place_pins -exclude regions  (default "top:* bottom:*")
source /app/pdk/setup.tcl

proc envd {name def} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $def
}
set netlist  [envd FLOW_NETLIST /app/out/xtea_synth.v]
set outdir   [envd FLOW_OUT /app/out]
set util     [envd FP_UTIL 90]
set ar       [envd FP_AR 1.0]
set margin   [envd FP_MARGIN 0.46]
set margin_y [envd FP_MARGIN_Y 0.68]
set pin_adj  [envd PL_PINADJ 0]
# no pins on the top/bottom edges: there the first row is only margin_y away
set pin_exclude [envd PIN_EXCLUDE "top:* bottom:*"]
set dens     [envd PL_DENS 0.70]
set seed     [envd FLOW_SEED 1]
set threads  [envd FLOW_THREADS 4]
set cts_bufs [envd CTS_BUFS "sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8"]
set cts_root [envd CTS_ROOT sky130_fd_sc_hd__clkbuf_8]
set pl_td    [envd PL_TD 1]
set cts_args [envd CTS_ARGS ""]
set cts_mode [envd CTS_MODE icg]
set icg_cell [envd ICG_CELL sky130_fd_sc_hd__dlclkp_4]
set_thread_count $threads
file mkdir $outdir

edb_read_lefs
edb_read_libs
read_verilog $netlist
link_design xtea
read_sdc [envd FLOW_SDC /app/constraint.sdc]
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)
source /app/flow/lvs_avoid.tcl
set_dont_use $::lvs_avoid

# ------------------------------------------------------------ floorplan
# Core sized for $util of the netlist cell area and snapped to whole sites
# and rows; the die adds $margin (x, whole sites) and $margin_y (y, whole
# met1 tracks, 0.34 um) on each side (no rings, pins on the die edge).
# initialize_floorplan only puts rows on multiples of the row height, so the
# rows are built at y = 0 and then shifted up by the y margin.
set cell_area [expr {[rsz::design_area] * 1e12}]
set core_a [expr {$cell_area / ($util / 100.0)}]
set core_h [expr {ceil(sqrt($core_a * $ar) / 2.72) * 2.72}]
set core_w [expr {ceil($core_a / $core_h / 0.46) * 0.46}]
set core_x [expr {ceil($margin / 0.46 - 1e-6) * 0.46}]
set die_w  [expr {$core_w + 2 * $core_x}]
initialize_floorplan -die_area [list 0 0 $die_w $core_h] \
  -core_area [list $core_x 0 [expr {$core_x + $core_w}] $core_h] -site $::env(PLACE_SITE)
set blk [ord::get_db_block]
set dy  [expr {round(ceil($margin_y / 0.34 - 1e-6) * 340)}]
set rows {}
foreach r [$blk getRows] {
  set o [$r getOrigin]
  lappend rows [list [$r getName] [$r getSite] [lindex $o 0] [expr {[lindex $o 1] + $dy}] \
    [$r getOrient] [$r getDirection] [$r getSiteCount] [$r getSpacing]]
  odb::dbRow_destroy $r
}
foreach r $rows { odb::dbRow_create $blk {*}$r }
set d [$blk getDieArea]
set c [$blk getCoreArea]
$blk setDieArea [odb::new_Rect 0 0 [$d xMax] [expr {[$d yMax] + 2 * $dy}]]
$blk setCoreArea [odb::new_Rect [$c xMin] [expr {[$c yMin] + $dy}] [$c xMax] [expr {[$c yMax] + $dy}]]
source $::env(PLATFORM_DIR)/make_tracks.tcl
source $::env(PLATFORM_DIR)/fastroute.tcl
remove_buffers
set tie [lindex $::env(TIELO_CELL_AND_PORT) 0]
foreach {tc tp} [list $tie [lindex $::env(TIELO_CELL_AND_PORT) 1] $tie [lindex $::env(TIEHI_CELL_AND_PORT) 1]] {
  set lc [lindex [get_lib_cell $tc] 0]
  repair_tie_fanout -separation 0 [get_name [get_property $lc library]]/$tc/$tp
}
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

# ------------------------------------------------------------ placement
global_placement -skip_io -density $dens -random_seed $seed {*}[expr {$pin_adj ? {} : {-disable_pin_density_adjust}}]
set pin_ex {}
foreach e $pin_exclude { lappend pin_ex -exclude $e }
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) {*}$pin_ex
set gpl_opts [list -density $dens -random_seed $seed -routability_driven]
if {!$pin_adj} { lappend gpl_opts -disable_pin_density_adjust }
if {$pl_td} { lappend gpl_opts -timing_driven }
global_placement {*}$gpl_opts
estimate_parasitics -placement
repair_design
detailed_placement
improve_placement
optimize_mirroring
check_placement -verbose

# ------------------------------------------------------------ CTS
if {$cts_mode eq "icg"} {
  # Every gated register bank (<= ~100 flops) is driven straight from its
  # clock gate, upsized to $icg_cell; no buffer tree.  Only long nets get
  # repeaters.
  foreach inst [get_cells -filter "ref_name =~ sky130_fd_sc_hd__dlclkp_*"] {
    replace_cell $inst $icg_cell
  }
  repair_clock_nets
} else {
  clock_tree_synthesis -sink_clustering_enable -repair_clock_nets \
    -buf_list $cts_bufs -root_buf $cts_root {*}$cts_args
}
set_propagated_clock [all_clocks]
estimate_parasitics -placement
detailed_placement
estimate_parasitics -placement
repair_timing -setup -hold -hold_margin 0.05 -verbose
detailed_placement
check_placement -verbose

# ------------------------------------------------------------ global route
pin_access
global_route -congestion_iterations 30 -allow_congestion
estimate_parasitics -global_routing
repair_design
global_route -start_incremental
detailed_placement
global_route -end_incremental
estimate_parasitics -global_routing
repair_timing -setup -hold -hold_margin 0.05 -verbose
global_route -start_incremental
detailed_placement
global_route -end_incremental
check_placement -verbose
estimate_parasitics -global_routing
report_wns
report_tns

# ------------------------------------------------------------ detail route
detailed_route -output_drc $outdir/5_route_drc.rpt -verbose 1 -droute_end_iter 64
set ant_iter 0
while {[check_antennas] && $ant_iter < 3} {
  repair_antennas
  detailed_route -output_drc $outdir/5_route_drc.rpt -verbose 1 -droute_end_iter 64
  incr ant_iter
}
filler_placement $::env(FILL_CELLS)
check_placement -verbose
global_connect

write_db $outdir/6_final.odb
write_def $outdir/6_final.def
write_verilog $outdir/6_final.v
write_verilog -include_pwr_gnd $outdir/6_final_pwr.v

# ------------------------------------------------------------ reports
estimate_parasitics -global_routing
report_design_area
report_wns
report_tns
report_worst_slack -min
report_check_types -max_slew -max_capacitance -max_fanout -violators
check_antennas
