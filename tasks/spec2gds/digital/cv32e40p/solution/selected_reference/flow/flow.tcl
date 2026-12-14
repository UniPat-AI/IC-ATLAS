# /app/flow/flow.tcl — OpenROAD place-and-route recipe for cv32e40p_top (sky130hd).
# Run: openroad -exit /app/flow/flow.tcl
source /app/pdk/setup.tcl
source /app/flow/common.tcl
source /app/flow/pinfix.tcl
source /app/flow/clkbuf.tcl

proc envd {name default} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $default
}

set top       cv32e40p_top
set out       [envd OUT /app/out]
set netlist   [envd NETLIST $out/1_synth.v]
set core_util [envd CORE_UTIL 50]
set place_den [envd PLACE_DENSITY_T 0.65]
set threads   [envd THREADS 16]
set hold_m    [envd HOLD_MARGIN 0.15]
set_thread_count $threads

set diode  sky130_fd_sc_hd__diode_2
set tiehi  [join $::env(TIEHI_CELL_AND_PORT) /]
set tielo  [join $::env(TIELO_CELL_AND_PORT) /]

proc stage {msg} { puts "\n==== [clock format [clock seconds] -format %T] $msg ====" }

# PLACE_ODB=<3_place.odb>: resume from a placed database (skips read..placement)
if {[envd PLACE_ODB ""] ne ""} {
  stage "read placed $::env(PLACE_ODB)"
  edb_read_libs
  read_db $::env(PLACE_ODB)
  read_sdc /app/constraint.sdc
  source $::env(PLATFORM_DIR)/setRC.tcl
  set_dont_use $::env(DONT_USE_CELLS)
} else {
  # ------------------------------------------------------------------ read
  stage "read"
  edb_read_lefs
  edb_read_libs
  read_verilog $netlist
  link_design $top
  read_sdc /app/constraint.sdc
  source $::env(PLATFORM_DIR)/setRC.tcl
  set_dont_use $::env(DONT_USE_CELLS)

  # ------------------------------------------------------------------ floorplan
  stage "floorplan"
  initialize_floorplan -utilization $core_util -aspect_ratio 1.0 -core_space 4 \
    -site $::env(PLACE_SITE)
  source $::env(PLATFORM_DIR)/make_tracks.tcl
  # drop synthesis buffers; the resizer re-buffers with real placement
  remove_buffers
  name_port_nets
  source $::env(PLATFORM_DIR)/tapcell.tcl
  source $::env(PLATFORM_DIR)/pdn.tcl
  pdngen

  # ------------------------------------------------------------------ placement
  stage "global placement"
  global_placement -density $place_den -skip_io
  place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V)
  global_placement -density $place_den -timing_driven -keep_resize_below_overflow [envd GPL_KEEP 1.0]
  # one-level clock buffering (clkbuf.tcl): clk_i clusters + split clock gates
  if {[envd CLKBUF 1]} {
    buffer_clocks clk_i sky130_fd_sc_hd__clkbuf_16 [envd CLKBUF_MAX 40] [envd ICG_MAX 64]
  }

  stage "repair design"
  repair_tie_fanout -separation 5 $tielo
  repair_tie_fanout -separation 5 $tiehi
  estimate_parasitics -placement
  repair_design -slew_margin 20 -cap_margin 20
  detailed_placement
  optimize_mirroring
  check_placement
  write_db $out/3_place.odb
}

# ------------------------------------------------------------------ CTS
stage "cts"
# CTS_MODE none (default): clk_i is routed straight to the ungated flops and
# the clock gates (dlclkp_4), which drive their register groups directly;
# lowest insertion delay on the I/O paths. CTS_MODE root: clkbuf_16 tree on
# clk_i only.
set cts_mode [envd CTS_MODE none]
if {$cts_mode eq "root"} {
  clock_tree_synthesis -apply_ndr none -clk_nets clk_i \
    -root_buf sky130_fd_sc_hd__clkbuf_16 -buf_list {sky130_fd_sc_hd__clkbuf_16}
}
set_propagated_clock [all_clocks]
estimate_parasitics -placement
if {$cts_mode ne "none"} { repair_clock_nets }
detailed_placement
estimate_parasitics -placement
repair_timing -setup -setup_margin 0.0 -repair_tns 100
repair_timing -hold -hold_margin $hold_m
detailed_placement
check_placement

# ------------------------------------------------------------------ global route
stage "global route"
source $::env(PLATFORM_DIR)/fastroute.tcl
global_route -congestion_iterations 100 -verbose
estimate_parasitics -global_routing
repair_design -slew_margin 20 -cap_margin 20
repair_timing -setup -repair_tns 100
repair_timing -hold -hold_margin $hold_m
global_route -start_incremental
detailed_placement
global_route -end_incremental -congestion_iterations 100
repair_antennas $diode -iterations 5 -ratio_margin [envd ANT_MARGIN 50]
detailed_placement
check_placement
estimate_parasitics -global_routing
report_worst_slack -max
report_worst_slack -min
write_db $out/5_grt.odb
report_design_area
if {[envd STOP_AFTER_GRT 0]} { exit }

# ------------------------------------------------------------------ detailed route
stage "detailed route"
set drt_args [list -droute_end_iter 64 -output_drc $out/5_route_drc.rpt -verbose 1]
detailed_route {*}$drt_args
# post-route antenna fixing: diodes + incremental re-route until clean
set ant_iter 0
while {[check_antennas] && $ant_iter < 5} {
  repair_antennas $diode -iterations 3
  detailed_route {*}$drt_args
  incr ant_iter
}
cover_pins
check_antennas -report_file $out/antenna.rpt
filler_placement $::env(FILL_CELLS)
check_placement

# ------------------------------------------------------------------ reports + write
stage "finish"
name_port_nets
# power pins of cells added after pdngen (resizer buffers, hold delays, diodes,
# fill) are only tied to VDD/VSS by re-applying the global connection rules
global_connect
write_db  $out/6_final.odb
write_def $out/6_final.def
write_verilog $out/6_final.v
write_verilog -include_pwr_gnd $out/6_final_pg.v

estimate_parasitics -global_routing
report_worst_slack -max
report_worst_slack -min
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_design_area
