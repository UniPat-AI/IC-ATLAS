# /app/flow/flow.tcl — OpenROAD place-and-route of gcd on sky130hd.
# Run: openroad -exit /app/flow/flow.tcl
# Env knobs (optional, for exploration):
#   FLOW_NETLIST  synthesized netlist          (default /app/out/1_synth.v)
#   FLOW_OUT      output directory             (default /app/out)
#   CORE_UTIL     floorplan utilization        (default 0.78)
#   CORE_MARGIN   core-to-die spacing, um      (default 0.0)
#   PLACE_DENS    global placement density     (default 0.90)
#   USE_CTS       1 = build a clock tree       (default 0)
#   FLOW_SDC      target constraints           (default /app/constraint.sdc)
#   STOP_PLACE    1 = stop before routing and report placement estimates
#   GRT_ADJ       global routing capacity derating on met1-met3 (default 0.3)

source /app/pdk/setup.tcl

proc knob {name default} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $default
}
set netlist  [knob FLOW_NETLIST /app/out/1_synth.v]
set out      [knob FLOW_OUT /app/out]
set util     [knob CORE_UTIL 0.78]
set margin   [knob CORE_MARGIN 0.0]
set dens     [knob PLACE_DENS 0.90]
set use_cts  [knob USE_CTS 0]
set sdc      [knob FLOW_SDC /app/constraint.sdc]
file mkdir $out

#---------------------------------------------------------------- read design
edb_read_lefs
edb_read_libs
read_verilog $netlist
link_design gcd
read_sdc $sdc
source $::env(PLATFORM_DIR)/setRC.tcl
source /app/flow/dont_use.tcl
set_dont_use [concat $::env(DONT_USE_CELLS) $::lvs_bad_cells]

#---------------------------------------------------------------- floorplan
# Square-ish core sized from the instance area, snapped to the site grid
# (0.46 um sites, 2.72 um rows); the margin is snapped the same way.
set inst_area 0.0
foreach inst [[ord::get_db_block] getInsts] {
  set m [$inst getMaster]
  set inst_area [expr {$inst_area + [ord::dbu_to_microns [$m getWidth]] * [ord::dbu_to_microns [$m getHeight]]}]
}
set side  [expr {sqrt($inst_area / $util)}]
set nrows [expr {int(ceil($side / 2.72))}]
set ncols [expr {int(ceil($inst_area / $util / ($nrows * 2.72) / 0.46))}]
set mx [expr {round($margin / 0.46) * 0.46}]
set my [expr {round($margin / 2.72) * 2.72}]
set cw [expr {$ncols * 0.46}]
set ch [expr {$nrows * 2.72}]
initialize_floorplan -site $::env(PLACE_SITE) \
  -die_area  [list 0 0 [expr {$cw + 2*$mx}] [expr {$ch + 2*$my}]] \
  -core_area [list $mx $my [expr {$mx + $cw}] [expr {$my + $ch}]]
source $::env(PLATFORM_DIR)/make_tracks.tcl
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

#---------------------------------------------------------------- placement
global_placement -skip_io -density $dens
# keep top/bottom pins away from the PDN via stacks under the met4 straps
set excl {}
foreach net {VDD VSS} {
  foreach sw [[[ord::get_db_block] findNet $net] getSWires] {
    foreach box [$sw getWires] {
      if {[$box isVia] || [[$box getTechLayer] getName] ne "met4"} continue
      set x0 [expr {[ord::dbu_to_microns [$box xMin]] - 1.5}]
      set x1 [expr {[ord::dbu_to_microns [$box xMax]] + 1.5}]
      lappend excl -exclude top:$x0-$x1 -exclude bottom:$x0-$x1
    }
  }
}
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) {*}$excl
global_placement -density $dens
estimate_parasitics -placement
# margins: extracted wire caps come out above the placement estimate
repair_design -slew_margin 30 -cap_margin 30
detailed_placement
estimate_parasitics -placement
repair_timing -setup -skip_last_gasp
detailed_placement

#---------------------------------------------------------------- clock
if {$use_cts} {
  clock_tree_synthesis -root_buf sky130_fd_sc_hd__clkbuf_4 \
    -buf_list {sky130_fd_sc_hd__clkbuf_2 sky130_fd_sc_hd__clkbuf_4}
  set_propagated_clock [all_clocks]
  detailed_placement
}
estimate_parasitics -placement
repair_timing -hold -hold_margin 0.05
detailed_placement
optimize_mirroring
check_placement

write_db $out/3_place.odb
if {[knob STOP_PLACE 0]} {
  source /app/tb/explore/place_report.tcl
  exit
}

#---------------------------------------------------------------- routing
# signals stay on met1-met3: stacked via2/via3 pads on met3 trip min-area
set ::env(MAX_ROUTING_LAYER) met3
set ::env(MIN_CLK_ROUTING_LAYER) met1
source $::env(PLATFORM_DIR)/fastroute.tcl
set_global_routing_layer_adjustment met1-met3 [knob GRT_ADJ 0.3]
global_route -congestion_iterations 50 -allow_congestion
estimate_parasitics -global_routing
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3
detailed_route -output_drc $out/5_route_drc.rpt -droute_end_iter 64 -verbose 0
filler_placement $::env(FILL_CELLS)
check_placement
global_connect
check_antennas -report_file $out/antenna.rpt

#---------------------------------------------------------------- outputs
write_db $out/6_final.odb
write_def $out/6_final.def
write_verilog $out/6_final.v
puts "flow done"
