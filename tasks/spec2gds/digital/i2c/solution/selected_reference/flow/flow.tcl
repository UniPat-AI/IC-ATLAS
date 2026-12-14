# /app/flow/flow.tcl — OpenROAD place-and-route for i2c_master_axil (sky130hd).
# Run: openroad -exit /app/flow/flow.tcl
source /app/pdk/setup.tcl
source /app/flow/lvs_dont_use.tcl

proc envdef {name def} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $def
}

set top        i2c_master_axil
set netlist    [envdef NETLIST /app/out/1_synth.v]
set out_dir    [envdef FLOW_OUT /app/out]
set sdc        [envdef SDC_FILE /app/constraint.sdc]
set util       [envdef CORE_UTIL 0.85]
set aspect     [envdef ASPECT 1.0]
set margin     [envdef CORE_MARGIN 2.0]
set gp_dens    [envdef PLACE_DENS 0]
set die_w      [envdef DIE_W 0]
set die_h      [envdef DIE_H 0]
set threads    [envdef THREADS 16]
set do_setup   [envdef REPAIR_SETUP 1]
set hold_mgn   [envdef HOLD_MARGIN 0.08]
set drt_iter   [envdef DRT_ITER 64]
set stage_dir  [envdef STAGE_DIR ""]
set cts_skip_gated [envdef CTS_SKIP_GATED 1]
set cts_mode   [envdef CTS_MODE none]
file mkdir $out_dir
set_thread_count $threads

edb_read_lefs
edb_read_libs
read_verilog $netlist
link_design $top
read_sdc $sdc
source $::env(PLATFORM_DIR)/setRC.tcl

set dont_use $::env(DONT_USE_CELLS)
lappend dont_use sky130_fd_sc_hd__clkdlybuf4s* sky130_fd_sc_hd__dlygate4sd* sky130_fd_sc_hd__dlymetal6s*
set_dont_use $dont_use

# The row clock gates of the command / write queues sit below the queue's
# push clock gate; a stronger cell there shortens the launch clock latency
# of the queue read paths (the critical paths into cmd_head / sh).
set row_icg [envdef ROW_ICG sky130_fd_sc_hd__dlclkp_2]
if {$row_icg ne "sky130_fd_sc_hd__dlclkp_1"} {
  set n 0
  foreach icg [get_cells -quiet -filter "ref_name == sky130_fd_sc_hd__dlclkp_1"] {
    set cn [get_full_name [get_nets -of_objects [get_pins [get_full_name $icg]/CLK]]]
    if {[string match "u_cmdq.u_wcg.gclk" $cn] || [string match "u_wrq.u_wcg.gclk" $cn]} {
      replace_cell $icg $row_icg
      incr n
    }
  }
  puts "ROW_ICG: $n row clock gates -> $row_icg"
}

# ---------------------------------------------------------------- floorplan
if {$die_w > 0} {
  set cw [expr {$die_w - 2*$margin}]
  set ch [expr {$die_h - 2*$margin}]
  initialize_floorplan -site $::env(PLACE_SITE) \
    -die_area [list 0 0 $die_w $die_h] \
    -core_area [list $margin $margin [expr {$margin + $cw}] [expr {$margin + $ch}]]
} else {
  initialize_floorplan -site $::env(PLACE_SITE) -utilization [expr {$util*100}] \
    -aspect_ratio $aspect -core_space $margin
}
source $::env(PLATFORM_DIR)/make_tracks.tcl
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) -min_distance 2 -min_distance_in_tracks
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

set die [ord::get_die_area]
puts "DIE_AREA_UM2 [expr {([lindex $die 2]-[lindex $die 0])*([lindex $die 3]-[lindex $die 1])}] die=$die"

# ---------------------------------------------------------------- placement
if {$gp_dens == 0} { set gp_dens [expr {min(0.95, $util + 0.08)}] }
global_placement -density $gp_dens -timing_driven -routability_driven -pad_left 0 -pad_right 0
estimate_parasitics -placement
repair_design -slew_margin 10 -cap_margin 10
repair_tie_fanout -separation 5 sky130_fd_sc_hd__conb_1/HI
repair_tie_fanout -separation 5 sky130_fd_sc_hd__conb_1/LO
detailed_placement
optimize_mirroring
check_placement
estimate_parasitics -placement
if {$do_setup} { repair_timing -setup -skip_last_gasp }

if {$stage_dir ne ""} { write_db $stage_dir/2_place.odb }

# ---------------------------------------------------------------- CTS
# CTS_MODE none: the clock port drives the ICGs and ungated flops directly
# (no clock buffers), so every ICG / ungated flop sits at the same logical
# depth (gated flops one ICG deeper).  This also keeps zero-delay gate-level
# simulation race-free.  CTS_MODE triton: TritonCTS tree on the root net.
if {$cts_mode eq "triton"} {
  # Small ICG-gated subnets are driven directly by their ICG; only the
  # root clock net gets a buffered tree.
  if {$cts_skip_gated} {
    set gated {}
    foreach icg [get_cells -quiet -filter "ref_name == sky130_fd_sc_hd__dlclkp_1"] {
      lappend gated [get_full_name [get_nets -of_objects [get_pins -of_objects $icg -filter "direction == output"]]]
    }
    if {[llength $gated]} { set_cts_config -skip_nets $gated }
  }
  clock_tree_synthesis -root_buf sky130_fd_sc_hd__clkbuf_16 \
    -buf_list {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8 sky130_fd_sc_hd__clkbuf_16} \
    -sink_clustering_enable -repair_clock_nets
}
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_design -slew_margin 10 -cap_margin 10
detailed_placement
estimate_parasitics -placement
if {$do_setup} { repair_timing -setup -skip_last_gasp }
repair_timing -hold -hold_margin $hold_mgn
detailed_placement
check_placement

# ---------------------------------------------------------------- global route
source $::env(PLATFORM_DIR)/fastroute.tcl
global_route -congestion_iterations 50 -allow_congestion
estimate_parasitics -global_routing
repair_design -slew_margin 5 -cap_margin 5
if {$do_setup} { repair_timing -setup -skip_last_gasp }
repair_timing -hold -hold_margin $hold_mgn
detailed_placement
check_placement
global_route -start_incremental
global_route -end_incremental -allow_congestion
estimate_parasitics -global_routing

# antenna pre-check on global routes (its rerouting does not allow
# congestion; on failure fall back to a fresh global route, the antenna
# repair after detail routing still runs)
if {[catch {repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3} err]} {
  puts "WARNING: antenna pre-repair skipped: $err"
  global_route -congestion_iterations 50 -allow_congestion
}
detailed_placement
check_placement

# ---------------------------------------------------------------- detail route
if {$stage_dir ne ""} { write_db $stage_dir/4_grt.odb }
set drt_args [list -output_drc $out_dir/5_route_drc.rpt -droute_end_iter $drt_iter -verbose 0]
detailed_route {*}$drt_args
set ant_it 0
while {[check_antennas] && $ant_it < 5} {
  repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3
  detailed_route {*}$drt_args
  incr ant_it
}
check_antennas -report_file $out_dir/antenna.rpt

# ---------------------------------------------------------------- fill
filler_placement $::env(FILL_CELLS)
check_placement
global_connect
write_db $out_dir/6_final.odb
write_def $out_dir/6_final.def
write_verilog $out_dir/6_final.v

# ---------------------------------------------------------------- reports
estimate_parasitics -global_routing
report_worst_slack -max
report_worst_slack -min
report_check_types -violators
puts "FLOW_DONE"
