# /app/flow/flow.tcl -- OpenROAD place-and-route of ocs_audio on sky130hd.
# Run: openroad -exit /app/flow/flow.tcl   (after yosys -c /app/flow/synth.tcl)
# Env knobs: FLOW_OUT (out dir), CORE_UTIL, PLACE_DENS, FLOW_THREADS.
source /app/pdk/setup.tcl

proc envd {name def} { expr {[info exists ::env($name)] ? $::env($name) : $def} }

set out     [envd FLOW_OUT /app/out]
set netlist [envd FLOW_NETLIST $out/1_synth.v]
set util    [envd CORE_UTIL 60]
set dens    [envd PLACE_DENS 0.70]
set gpl_td  [envd GPL_TD 1]
set hold_m1 [envd HOLD_M1 0.02]
set hold_m2 [envd HOLD_M2 0.01]
set_thread_count [envd FLOW_THREADS 4]
file mkdir $out

edb_read_lefs
edb_read_libs
read_verilog $netlist
link_design ocs_audio
read_sdc /app/constraint.sdc
source $::env(PLATFORM_DIR)/setRC.tcl

# Cells whose GDS does not match their CDL under the LVS deck (found by
# LVS of one instance of every cell, work/celllvs).
set lvs_bad {}
foreach c {a2111oi_2 a211oi_4 a21boi_2 a21oi_2 a31o_4 ha_4 o2111a_4 o211a_4 o211ai_4} { lappend lvs_bad sky130_fd_sc_hd__$c }
set_dont_use [concat $::env(DONT_USE_CELLS) $lvs_bad]

# ---------------------------------------------------------------- floorplan
initialize_floorplan -utilization $util -aspect_ratio 1 -core_space 2 -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) -random
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

# ---------------------------------------------------------------- placement
global_placement -skip_io -density $dens
# volumeN = nor3(vol_n, adk_con[N], adk_con[N+4]) is the in->out critical
# path; keep those pins together so the gate sits next to both.
set pin_groups {}
for {set c 0} {$c < 4} {incr c} {
  lappend pin_groups -group_pins [concat [get_ports "adk_con\[$c\]"] [get_ports "adk_con\[[expr {$c + 4}]\]"] \
                                         [get_ports "volume$c*"]]
}
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) -min_distance 2 {*}$pin_groups
# Timing-driven placement sizes buffers using estimated interconnect.
if {$gpl_td} {
  global_placement -timing_driven -routability_driven -density $dens
} else {
  global_placement -routability_driven -density $dens
}
estimate_parasitics -placement
repair_design
repair_tie_fanout -separation 5 sky130_fd_sc_hd__conb_1/HI
repair_tie_fanout -separation 5 sky130_fd_sc_hd__conb_1/LO
detailed_placement
optimize_mirroring
check_placement

# ---------------------------------------------------------------- clock
# No clock tree: CLK_I fans out to the 64 ICGs and the few ungated flops
# directly; each ICG drives its own small register group.
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_timing -setup -skip_last_gasp
repair_timing -hold -hold_margin $hold_m1
detailed_placement
check_placement

# ---------------------------------------------------------------- global route
source $::env(PLATFORM_DIR)/fastroute.tcl
global_route -guide_file $out/route.guide -congestion_iterations 50
estimate_parasitics -global_routing
global_route -start_incremental
repair_timing -hold -hold_margin $hold_m2
detailed_placement
global_route -end_incremental
repair_antennas -jumper_only -iterations 5 -ratio_margin 40
check_placement

# ---------------------------------------------------------------- detail route
write_db $out/4_grt.odb
detailed_route -output_drc $out/5_route_drc.rpt -droute_end_iter 64 -verbose 1
write_db $out/5_route.odb

# Antenna clean-up: leftover violations are buffered in 4_grt.odb, which is
# detail-routed again from scratch, each step in a fresh process.
set or [info nameofexecutable]
for {set pass 0} {$pass < 3} {incr pass} {
  set ::env(ANT_PASS) $pass
  if {[catch {exec $or -exit /app/flow/antchk.tcl >@ stdout 2>@ stderr} msg opts]} {
    if {[lindex [dict get $opts -errorcode] 0] eq "CHILDSTATUS" && [lindex [dict get $opts -errorcode] 2] == 3} break
    error $msg
  }
  exec $or -exit /app/flow/antroute.tcl >@ stdout 2>@ stderr
}

# Fill and final export.
exec $or -exit /app/flow/finish.tcl >@ stdout 2>@ stderr
