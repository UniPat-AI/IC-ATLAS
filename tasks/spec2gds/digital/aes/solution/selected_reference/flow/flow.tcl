# /app/flow/flow.tcl -- OpenROAD place-and-route for aes on sky130hd.
# Run: openroad -exit /app/flow/flow.tcl
source /app/pdk/setup.tcl

proc envd {name default} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $default
}

set top      aes
set outdir   [envd FLOW_OUT /app/out]
set netlist  [envd FLOW_NETLIST /app/out/1_synth.v]
set util     [envd FLOW_UTIL 45]
set gp_dens  [envd FLOW_GP_DENSITY 0.60]
set threads  [envd FLOW_THREADS 8]
set sdc      [envd FLOW_SDC /app/constraint.sdc]
file mkdir $outdir

set_thread_count $threads

edb_read_lefs
edb_read_libs
read_verilog $netlist
link_design $top
read_sdc $sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)
# cells whose GDS device topology differs from their CDL subcircuit (KLayout LVS mismatch)
set_dont_use {sky130_fd_sc_hd__a2111oi_2 sky130_fd_sc_hd__a211oi_4 sky130_fd_sc_hd__a21boi_2
  sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a31o_4 sky130_fd_sc_hd__ha_4
  sky130_fd_sc_hd__o2111a_4 sky130_fd_sc_hd__o211a_4 sky130_fd_sc_hd__o211ai_4}

# ---------------------------------------------------------------- floorplan
initialize_floorplan -utilization $util -aspect_ratio 1 -core_space 2 -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
remove_buffers
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) -min_distance 2 -min_distance_in_tracks
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

# ---------------------------------------------------------------- placement
# whitespace next to every cell eases pin access in the dense S-box logic
set pad [envd FLOW_PAD 0]
if {$pad > 0} { set_placement_padding -global -right $pad }
global_placement -density $gp_dens {*}[envd FLOW_GPL_ARGS {-timing_driven -routability_driven}]
estimate_parasitics -placement
# margins leave room for the post-route parasitics
repair_design -slew_margin 20 -cap_margin 20
repair_tie_fanout -separation 2 {*}[string map {" " "/"} $::env(TIELO_CELL_AND_PORT)]
repair_tie_fanout -separation 2 {*}[string map {" " "/"} $::env(TIEHI_CELL_AND_PORT)]
detailed_placement
estimate_parasitics -placement
if {[envd FLOW_STOP ""] eq "place"} {
  puts "=== pre-repair"
  report_worst_slack -max
  report_design_area
  report_checks -path_delay max -fields {fanout} -digits 3
  exit
}
repair_timing -setup -skip_last_gasp
detailed_placement
puts "=== post-place"
report_worst_slack -max
report_design_area
if {[envd FLOW_STOP ""] eq "postplace"} { exit }

# ---------------------------------------------------------------- CTS
clock_tree_synthesis {*}[envd FLOW_CTS_ARGS {-root_buf sky130_fd_sc_hd__clkbuf_8 \
  -buf_list {sky130_fd_sc_hd__clkbuf_2 sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8} \
  -sink_clustering_enable -dont_use_dummy_load}]
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_clock_nets
detailed_placement
estimate_parasitics -placement
repair_timing -setup -skip_last_gasp
repair_timing -hold -hold_margin 0.1
detailed_placement
check_placement
puts "=== post-cts"
report_worst_slack -max
report_worst_slack -min
report_design_area

# ---------------------------------------------------------------- global route
source $::env(PLATFORM_DIR)/fastroute.tcl
global_route -congestion_iterations 50 -allow_congestion -verbose
estimate_parasitics -global_routing
puts "=== grt-pre"
report_worst_slack -max
repair_design -slew_margin 20 -cap_margin 20
repair_timing -setup -skip_last_gasp
set rp [envd FLOW_RECOVER_POWER 0]
if {$rp > 0} { repair_timing -recover_power $rp }
repair_timing -hold -hold_margin 0.05
detailed_placement
check_placement
global_route -start_incremental
global_route -end_incremental
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3 -ratio_margin 10
detailed_placement
check_placement
estimate_parasitics -global_routing
puts "=== post-grt"
report_worst_slack -max
report_worst_slack -min
report_design_area

# ---------------------------------------------------------------- detailed route
if {[envd FLOW_SAVE_GRT ""] ne ""} { write_db $outdir/5_grt.odb }
if {[envd FLOW_STOP ""] eq "grt"} { exit }
set drt_args [list -output_drc $outdir/5_route_drc.rpt -verbose 1 -drc_report_iter_step 1 -droute_end_iter [envd FLOW_DRT_ITERS 64] {*}[envd FLOW_DRT_ARGS {}]]
detailed_route {*}$drt_args
if {[envd FLOW_STOP ""] eq "drt"} { exit }
set it 0
while {[check_antennas] && $it < 4} {
  repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3
  detailed_route {*}$drt_args
  incr it
}

# ---------------------------------------------------------------- finish
filler_placement $::env(FILL_CELLS)
global_connect
check_placement

extract_parasitics -ext_model_file $::env(RCX_RULES)
# RCX results reach STA only through SPEF
write_spef $outdir/6_final.spef
read_spef $outdir/6_final.spef

# DRT leaves via-only met3 islands below the min area rule (M2->M4 transitions jog
# between the offset met2/met4 tracks) and its own patches are lost when RCX orders
# the wires; pad each island with a legal same-net rectangle on the ordered wires
proc fix_minarea_patch {net layer x y dx1 dy1 dx2 dy2} {
  set n [[ord::get_db_block] findNet $net]
  set enc [odb::new_dbWireEncoder]
  $enc append [$n getWire]
  $enc newPath [[ord::get_db_tech] findLayer $layer] ROUTED
  $enc addPoint $x $y
  $enc addRect $dx1 $dy1 $dx2 $dy2
  $enc end
}
write_def $outdir/5_route.def
puts [exec python3 /app/flow/fix_minarea.py $outdir/5_route.def $::env(TECH_LEF) $outdir/5_minarea.tcl 2>@1]
source $outdir/5_minarea.tcl
check_antennas -report_file $outdir/antenna.rpt

puts "=== final"
report_worst_slack -max
report_worst_slack -min
report_tns
report_check_types -max_slew -max_capacitance -max_fanout -violators
report_design_area
report_power

write_db $outdir/6_final.odb
write_def $outdir/6_final.def
write_verilog $outdir/6_final.v
