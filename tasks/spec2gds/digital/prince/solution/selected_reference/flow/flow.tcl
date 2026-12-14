# /app/flow/flow.tcl -- OpenROAD place-and-route of `prince` on sky130hd.
# Run: openroad -exit /app/flow/flow.tcl
# Inputs : /app/out/1_synth.v (from synth.tcl), /app/constraint.sdc
# Output : /app/out/6_final.odb (+ .def, reports)
# Optional environment overrides: FLOW_NET, FLOW_OUT, FLOW_UTIL,
#   FLOW_AR, FLOW_DENSITY, FLOW_CORE_SPACE, FLOW_SDC

source /app/pdk/setup.tcl

proc envd {name default} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $default
}

set net_in     [envd FLOW_NET /app/out/1_synth.v]
set out        [envd FLOW_OUT /app/out]
set util       [envd FLOW_UTIL 62]
set ar         [envd FLOW_AR 1.0]
set density    [envd FLOW_DENSITY 0.70]
set core_space [envd FLOW_CORE_SPACE 2.0]
set sdc        [envd FLOW_SDC /app/constraint.sdc]
file mkdir $out
file mkdir $out/reports

set_thread_count [envd FLOW_THREADS 8]

#----------------------------------------------------------------------
# Read
#----------------------------------------------------------------------
edb_read_lefs
edb_read_libs
read_verilog $net_in
link_design prince
read_sdc $sdc
source $::env(PLATFORM_DIR)/setRC.tcl
source /app/flow/lvs_dont_use.tcl
set_dont_use [concat $::env(DONT_USE_CELLS) $lvs_dont_use]

#----------------------------------------------------------------------
# Floorplan
#----------------------------------------------------------------------
initialize_floorplan -utilization $util -aspect_ratio $ar \
  -core_space $core_space -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
remove_buffers

place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) \
  -corner_avoidance 2 -min_distance 2

source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

#----------------------------------------------------------------------
# Placement
#----------------------------------------------------------------------
global_placement -density $density -pad_left 0 -pad_right 0
estimate_parasitics -placement
repair_design
repair_tie_fanout -separation 5 sky130_fd_sc_hd__conb_1/HI
repair_tie_fanout -separation 5 sky130_fd_sc_hd__conb_1/LO
detailed_placement
if {[envd FLOW_RT 1]} {
  estimate_parasitics -placement
  repair_timing -setup -skip_last_gasp
  detailed_placement
}
improve_placement
detailed_placement
check_placement

#----------------------------------------------------------------------
# CTS
#----------------------------------------------------------------------
clock_tree_synthesis -root_buf sky130_fd_sc_hd__clkbuf_8 \
  -buf_list {sky130_fd_sc_hd__clkbuf_2 sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8} \
  -sink_clustering_enable
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_clock_nets
detailed_placement
estimate_parasitics -placement
if {[envd FLOW_RT 1]} { repair_timing -setup -skip_last_gasp }
repair_timing -hold -skip_last_gasp
detailed_placement
check_placement

#----------------------------------------------------------------------
# Global route
#----------------------------------------------------------------------
set_global_routing_layer_adjustment $::env(MIN_ROUTING_LAYER)-$::env(MAX_ROUTING_LAYER) [envd FLOW_GRT_ADJ 0.25]
set_routing_layers -clock $::env(MIN_CLK_ROUTING_LAYER)-$::env(MAX_ROUTING_LAYER)
set_routing_layers -signal $::env(MIN_ROUTING_LAYER)-$::env(MAX_ROUTING_LAYER)
global_route -congestion_iterations 100 -verbose -allow_congestion
estimate_parasitics -global_routing
repair_design
if {[envd FLOW_RT 1]} { repair_timing -setup -skip_last_gasp }
repair_timing -hold -skip_last_gasp
detailed_placement
global_route -start_incremental
# Small residual GRT overflow is left to the detailed router.
global_route -end_incremental -allow_congestion
if {[catch {repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3 -ratio_margin 10} err]} {
  puts "WARNING: pre-route antenna repair incomplete: $err"
  global_route -congestion_iterations 100 -allow_congestion
}
detailed_placement
check_placement

#----------------------------------------------------------------------
# Detailed route
#----------------------------------------------------------------------
estimate_parasitics -global_routing
puts "GRT_TIMING wns=[sta::worst_slack -max] whs=[sta::worst_slack -min] area=[rsz::design_area]"
if {[envd FLOW_SAVE_GRT 0]} { write_db $out/5_grt.odb }
set drt_args [list -output_drc $out/reports/5_route_drc.rpt -droute_end_iter 64 -verbose 1]
detailed_route {*}$drt_args
# Post-route antenna fix-up: diodes on the remaining violators, then re-route.
set ant_iter 0
while {[check_antennas] > 0 && $ant_iter < 5} {
  repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3 -ratio_margin 10
  detailed_route {*}$drt_args
  incr ant_iter
}
check_antennas -report_file $out/reports/antenna.rpt
filler_placement $::env(FILL_CELLS)
check_placement
# Tie supply pins of every cell inserted after pdngen (buffers, CTS, diodes, fillers).
global_connect

write_db $out/6_final.odb
write_def $out/6_final.def
write_verilog $out/6_final.v

#----------------------------------------------------------------------
# Self-report (extracted parasitics, measurement SDC)
#----------------------------------------------------------------------
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $::env(RCX_RULES)
read_sdc /etc/ic_atlas/measure.sdc
set_propagated_clock [all_clocks]
set rpt $out/reports/final.rpt
report_checks -path_delay max -fields {slew cap fanout} -digits 3 > $rpt
report_checks -path_delay min -digits 3 >> $rpt
report_check_types -max_slew -max_capacitance -max_fanout -violators >> $rpt
report_power >> $rpt
report_design_area >> $rpt
set wns [sta::worst_slack -max]
set whs [sta::worst_slack -min]
set die [[ord::get_db_block] getDieArea]
set dw [expr {[$die dx] / 1000.0}]
set dh [expr {[$die dy] / 1000.0}]
puts "RESULT wns=$wns whs=$whs effcp=[expr {25.9 - $wns}] die=${dw}x${dh} area=[expr {$dw*$dh}]"
