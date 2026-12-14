# /app/flow/flow.tcl -- OpenROAD place-and-route for EF_QSPI_XIP_CTRL (sky130hd)
# Run: openroad -exit /app/flow/flow.tcl
# Knobs (env, optional): OUT_DIR NETLIST CORE_UTIL ASPECT PLACE_DEN SDC_FILE
source /app/pdk/setup.tcl

proc knob {name default} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $default
}
set top       EF_QSPI_XIP_CTRL
set out_dir   [knob OUT_DIR /app/out]
set netlist   [knob NETLIST /app/out/1_synth.v]
set sdc_file  [knob SDC_FILE /app/constraint.sdc]
set util      [knob CORE_UTIL 60]
set aspect    [knob ASPECT 1.0]
set place_den [knob PLACE_DEN 0.70]
set margin    [knob CORE_MARGIN 2.0]
set cts_bufs  [knob CTS_BUFS {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8}]
set setup_margin [knob SETUP_MARGIN 0.0]
set hold_margin  [knob HOLD_MARGIN 0.05]
set hold_dont_use [knob HOLD_DONT_USE {}]
file mkdir $out_dir

edb_read_lefs
edb_read_libs
read_verilog $netlist
link_design $top
read_sdc $sdc_file
source $::env(PLATFORM_DIR)/setRC.tcl
# The placement/GRT wire estimate overstates the extracted (RCX) wire
# capacitance several-fold; scale it so repair works on the real paths.
set cap_scale [knob WIRE_CAP_SCALE 0.15]
set res_scale [knob WIRE_RES_SCALE 1.0]
if {$cap_scale != 1.0 || $res_scale != 1.0} {
  foreach {l c r} {li1 1.499e-04 7.176e-02 met1 1.72375E-04 1.20565E-03
                   met2 1.36233E-04 1.22132E-03 met3 2.14962E-04 1.66281E-04
                   met4 1.48128E-04 1.68093E-04 met5 1.54087E-04 1.83558E-05} {
    set_layer_rc -layer $l -capacitance [expr {$c * $cap_scale}] -resistance [expr {$r * $res_scale}]
  }
  set_wire_rc -signal -layer met1
  set_wire_rc -clock -layer met3
}
# a21oi_2: its layout folds the series nfet stack, which fails klayout LVS
set_dont_use [concat $::env(DONT_USE_CELLS) sky130_fd_sc_hd__a21oi_2]

# ---------------- floorplan ----------------
initialize_floorplan -utilization $util -aspect_ratio $aspect \
  -core_space $margin -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) -min_distance 2 -min_distance_in_tracks
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

# ---------------- placement ----------------
global_placement -density $place_den -pad_left 0 -pad_right 0
estimate_parasitics -placement
repair_design
set resynth [knob RESYNTH none]
if {$resynth ne "none"} {
  set_propagated_clock [all_clocks]
  estimate_parasitics -placement
  switch $resynth {
    restructure { restructure -target timing -liberty_file [lindex $::env(LIB_FILES) 0] \
                    -tielo_port $::env(TIELO_CELL_AND_PORT) -tiehi_port $::env(TIEHI_CELL_AND_PORT) -work_dir /tmp/rs_[pid] }
    resynth { resynth }
    anneal { resynth_annealing {*}[knob RESYNTH_OPTS {}] }
    genetic { resynth_genetic {*}[knob RESYNTH_OPTS {}] }
  }
  set_dont_use [concat $::env(DONT_USE_CELLS) sky130_fd_sc_hd__a21oi_2]
}

place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) -min_distance 2 -min_distance_in_tracks
global_placement -density $place_den -incremental -pad_left 0 -pad_right 0
detailed_placement
estimate_parasitics -placement
repair_design
detailed_placement

# ---------------- CTS ----------------
set cts_opts [knob CTS_OPTS {-sink_clustering_enable -dont_use_dummy_load -no_insertion_delay}]
if {![knob SKIP_CTS 1]} {
  clock_tree_synthesis -root_buf [lindex $cts_bufs end] -buf_list $cts_bufs {*}$cts_opts
}
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_clock_nets
detailed_placement
estimate_parasitics -placement
repair_timing -setup -setup_margin $setup_margin {*}[knob SETUP_OPTS {}]
set recover [knob RECOVER_POWER 0]
if {$recover > 0} { repair_timing -recover_power $recover }
if {$hold_dont_use ne ""} { set_dont_use $hold_dont_use }
repair_timing -hold -hold_margin $hold_margin
detailed_placement
check_placement -verbose

# ---------------- routing ----------------
source $::env(PLATFORM_DIR)/fastroute.tcl
global_route -congestion_iterations 50 -allow_congestion
estimate_parasitics -global_routing
repair_design
repair_timing -setup -setup_margin $setup_margin {*}[knob SETUP_OPTS {}]
repair_timing -hold -hold_margin $hold_margin
detailed_placement
global_route -congestion_iterations 50
# The global-route antenna estimate is pessimistic: diodes are only added
# if the detailed routes themselves still violate.
set pre_diodes [knob PRE_DIODES 0]
if {$pre_diodes} {
  repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5
  detailed_placement
  check_placement -verbose
  global_route -congestion_iterations 50
}

detailed_route -output_drc $out_dir/5_route_drc.rpt -droute_end_iter 64 -verbose 0
if {[check_antennas -report_file $out_dir/antenna.rpt] > 0} {
  repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5
  detailed_placement
  detailed_route -output_drc $out_dir/5_route_drc.rpt -droute_end_iter 64 -verbose 0
  check_antennas -report_file $out_dir/antenna.rpt
}
# The router only reaches into the IO pin shapes up to its access point;
# cover each pin shape with metal of its net (a wire along the pin's long
# axis, pin-wide) so the pin label at the pin centre lands on the net.
if {[knob PIN_COVER 1]} {
  foreach bt [[ord::get_db_block] getBTerms] {
    set net [$bt getNet]
    set wire [$net getWire]
    if {[$net getSigType] ne "SIGNAL" || $wire eq "NULL"} { continue }
    foreach bp [$bt getBPins] {
      foreach box [$bp getBoxes] {
        set x1 [$box xMin]; set y1 [$box yMin]; set x2 [$box xMax]; set y2 [$box yMax]
        set enc [odb::dbWireEncoder]
        $enc append $wire
        $enc newPath [$box getTechLayer] "ROUTED"
        if {$x2 - $x1 < $y2 - $y1} {
          set h [expr {($x2 - $x1) / 2}]; set x [expr {$x1 + $h}]
          $enc addPoint $x [expr {$y1 + $h}]
          $enc addPoint $x [expr {$y2 - $h}]
        } else {
          set h [expr {($y2 - $y1) / 2}]; set y [expr {$y1 + $h}]
          $enc addPoint [expr {$x1 + $h}] $y
          $enc addPoint [expr {$x2 - $h}] $y
        }
        $enc end
      }
    }
  }
}
filler_placement $::env(FILL_CELLS)
check_placement -verbose

# ---------------- reports ----------------
estimate_parasitics -placement
puts "==== final (placement RC) ===="
report_worst_slack -max
report_worst_slack -min
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_design_area

# cells inserted after pdngen (CTS, repair, fillers) need supply pins tied
global_connect
write_db $out_dir/6_final.odb
write_def $out_dir/6_final.def
write_verilog $out_dir/6_final.v
