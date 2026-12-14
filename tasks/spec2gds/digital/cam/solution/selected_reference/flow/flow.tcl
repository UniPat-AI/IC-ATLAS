# /app/flow/flow.tcl -- OpenROAD place-and-route for cam on sky130hd.
#   openroad -exit /app/flow/flow.tcl
# Knobs (environment, all optional):
#   OUT_DIR NETLIST CORE_UTIL PLACE_DENS THREADS SDC_FILE
#   START  first stage to run (place|cts|grt|drt|fin); later stages resume
#          from the database the previous stage wrote in OUT_DIR.
#   STOP   last stage to run.
#   GPL_TD 1 = timing-driven global placement.
source /app/pdk/setup.tcl

proc knob {name default} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $default
}

set out_dir    [knob OUT_DIR /app/out]
set netlist    [knob NETLIST $out_dir/1_synth.v]
set core_util  [knob CORE_UTIL 55]
set place_dens [knob PLACE_DENS 0.62]
set threads    [knob THREADS 8]
set sdc_file   [knob SDC_FILE /app/constraint.sdc]
set start      [knob START place]
set stop       [knob STOP fin]
set array      [knob ARRAY 1]
set gpl_td     [knob GPL_TD 0]
file mkdir $out_dir
if {$array} { source /app/flow/array_place.tcl }
set_thread_count $threads

set stages {place cts grt drt fin}
set i0 [lsearch $stages $start]
set i1 [lsearch $stages $stop]
proc want {s} { set i [lsearch $::stages $s]; expr {$i >= $::i0 && $i <= $::i1} }

proc rpt {tag} {
  puts "==== $tag  [clock format [clock seconds] -format %T]"
  report_worst_slack -max
  report_worst_slack -min
  report_tns
  report_design_area
}

proc load_stage {odb} {
  read_db $odb
  read_sdc $::sdc_file
  source $::env(PLATFORM_DIR)/setRC.tcl
  set_dont_use $::env(DONT_USE_CELLS)
}

# ---------------------------------------------------------------- place
if {[want place]} {
  edb_read_lefs
  edb_read_libs
  read_verilog $netlist
  link_design cam
  # keep the hand-built clock cells; drop yosys' port buffers
  set ckbufs [get_cells -quiet r*_ck*]
  if {[llength $ckbufs]} { set_dont_touch $ckbufs }
  remove_buffers
  if {[llength $ckbufs]} { unset_dont_touch $ckbufs }
  read_sdc $sdc_file
  source $::env(PLATFORM_DIR)/setRC.tcl
  set_dont_use $::env(DONT_USE_CELLS)

  if {$array} {
    ap_floorplan
  } else {
    initialize_floorplan -utilization $core_util -aspect_ratio 1.0 \
      -core_space 2.0 -site $::env(PLACE_SITE)
  }
  source $::env(PLATFORM_DIR)/make_tracks.tcl
  if {$array} {
    ap_rowinfo
    ap_taps
    ap_place_array FIRM
  } else {
    source $::env(PLATFORM_DIR)/tapcell.tcl
  }
  if {$array} { ap_pin_constraints }
  place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V)
  source $::env(PLATFORM_DIR)/pdn.tcl
  pdngen

  global_placement -density $place_dens -skip_io
  place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V)
  global_placement -density $place_dens -routability_driven \
    {*}[expr {$gpl_td ? "-timing_driven" : ""}]
  if {$array} { ap_set_status PLACED }
  estimate_parasitics -placement
  repair_design
  detailed_placement
  optimize_mirroring
  rpt "place"
  write_db $out_dir/3_place.odb
} else {
  edb_read_libs
}

# ---------------------------------------------------------------- cts
if {[want cts]} {
  if {$start eq "cts"} { load_stage $out_dir/3_place.odb }
  if {!$array} {
    clock_tree_synthesis -root_buf sky130_fd_sc_hd__clkbuf_16 \
      -buf_list {sky130_fd_sc_hd__clkbuf_8 sky130_fd_sc_hd__clkbuf_16} \
      -sink_clustering_enable -dont_use_dummy_load \
      -sink_clustering_size 50 -sink_clustering_max_diameter 100
  }
  # (array mode: the netlist carries its own one-level clock tree --
  #  clk port -> one clock gate per half row; hit and busy flops on the port)
  set_propagated_clock [all_clocks]
  estimate_parasitics -placement
  if {!$array} {
    repair_clock_nets
    detailed_placement
    estimate_parasitics -placement
  }
  repair_timing -setup -hold
  detailed_placement
  rpt "cts"
  write_db $out_dir/4_cts.odb
}

# ---------------------------------------------------------------- grt
if {[want grt]} {
  if {$start eq "grt"} { load_stage $out_dir/4_cts.odb; set_propagated_clock [all_clocks] }
  source $::env(PLATFORM_DIR)/fastroute.tcl
  global_route -congestion_iterations 50 \
    -congestion_report_file $out_dir/grt_congestion.rpt
  estimate_parasitics -global_routing
  repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3
  detailed_placement
  check_placement
  global_route -start_incremental
  global_route -end_incremental
  rpt "grt"
  write_db $out_dir/5_1_grt.odb
}

# ---------------------------------------------------------------- drt
if {[want drt]} {
  if {$start eq "drt"} { load_stage $out_dir/5_1_grt.odb; set_propagated_clock [all_clocks] }
  source $::env(PLATFORM_DIR)/fastroute.tcl
  detailed_route -droute_end_iter 64 -verbose 1 \
    -output_drc $out_dir/5_route_drc.rpt
  set ant_iter 0
  while {[check_antennas] && $ant_iter < 5} {
    repair_antennas sky130_fd_sc_hd__diode_2
    detailed_route -droute_end_iter 64 -verbose 1 \
      -output_drc $out_dir/5_route_drc.rpt
    incr ant_iter
  }
  filler_placement $::env(FILL_CELLS)
  check_placement
  rpt "drt"
  write_db $out_dir/5_2_route.odb
}

# ---------------------------------------------------------------- finish
if {[want fin]} {
  if {$start eq "fin"} { load_stage $out_dir/5_2_route.odb; set_propagated_clock [all_clocks] }
  # cells added by repair_* after pdngen have no power iterms yet
  global_connect
  check_antennas -report_file $out_dir/antenna.rpt
  write_db $out_dir/6_final.odb
  write_def $out_dir/6_final.def
  write_verilog $out_dir/6_final.v
  extract_parasitics -ext_model_file $::env(RCX_RULES)
  write_spef $out_dir/6_final.spef
  rpt "final"
  report_check_types -max_slew -max_capacitance -max_fanout -violators
}
