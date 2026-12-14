# /app/flow/flow.tcl — OpenROAD place-and-route for uart on sky130hd.
# Run: openroad -exit /app/flow/flow.tcl
# Reads $OUT_DIR/1_synth.v, writes $OUT_DIR/6_final.{odb,def,v}.
# Knobs (env, optional) are listed in the "knobs" block below.
source /app/pdk/setup.tcl
source /app/flow/dont_use.tcl

proc envd {name def} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $def
}

# ---- knobs
set out_dir   [envd OUT_DIR   /app/out]
set sdc       [envd FLOW_SDC  /app/constraint.sdc]
set die_w     [envd DIE_W     0]       ;# 0 -> use CORE_UTIL
set die_h     [envd DIE_H     0]
set core_util [envd CORE_UTIL 87]
set margin    [envd MARGIN    0]       ;# die edge to core edge (um), keep on site/row grid
set dens      [envd PLACE_DENS 0.88]
set do_cts    [envd DO_CTS    0]
set do_rt     [envd DO_REPAIR_TIMING 1]
set pdn_mode  [envd PDN_MODE  own]     ;# own | platform
set seed      [envd SEED      42]
set rt_util   [envd RT_MAX_UTIL 90]    ;# >0: cap on utilization growth from repair_timing (%)
set rt_args   {}
if {$rt_util > 0} { set rt_args [list -max_utilization $rt_util] }
proc rtiming {args} {
  # repair_timing errors out (RSZ-0025) when it hits the utilization cap; keep what it did.
  if {[catch {repair_timing {*}$args} err]} { puts "repair_timing stopped: $err" }
}

file mkdir $out_dir
set ::t0 [clock milliseconds]
proc tstamp {what} { puts [format "TIME %-24s %8.1f s" $what [expr {([clock milliseconds]-$::t0)/1000.0}]] }
set P $::env(PLATFORM_DIR)

edb_read_lefs
edb_read_libs
read_verilog [file join $out_dir 1_synth.v]
link_design uart
read_sdc $sdc
source $P/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)

# ---------------------------------------------------------------- floorplan
# Die = core + margins. Without DIE_W/DIE_H the core is sized from the
# synthesized cell area and CORE_UTIL, snapped to whole sites and rows.
set site_w 0.46
set row_h  2.72
set mx [envd MARGIN_X $margin]
set my [envd MARGIN_Y $margin]
if {$die_w <= 0} {
  set a 0.0
  foreach inst [[ord::get_db_block] getInsts] {
    set m [$inst getMaster]
    set a [expr {$a + [$m getWidth]*[$m getHeight]/1e6}]
  }
  set ca [expr {$a / ($core_util/100.0)}]
  set ar [envd ASPECT 1.0]
  set rows [expr {max(1, int(round(sqrt($ca*$ar)/$row_h)))}]
  set sites [expr {int(ceil($ca/($rows*$row_h)/$site_w))}]
  set die_w [expr {$sites*$site_w + 2*$mx}]
  set die_h [expr {$rows*$row_h + 2*$my}]
}
initialize_floorplan -site $::env(PLACE_SITE) \
  -die_area  [list 0 0 $die_w $die_h] \
  -core_area [list $mx $my [expr {$die_w - $mx}] [expr {$die_h - $my}]]
puts "FLOORPLAN die $die_w x $die_h"
source $P/make_tracks.tcl
remove_buffers

# ---------------------------------------------------------------- taps + PDN
source $P/tapcell.tcl
if {$pdn_mode eq "platform"} {
  source $P/pdn.tcl
} else {
  set m4_pitch [envd M4_PITCH 13.6]
  set m5_pitch [envd M5_PITCH 13.6]
  add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {^VPWR$} -power
  add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {^VPB$}
  add_global_connection -net {VSS} -inst_pattern {.*} -pin_pattern {^VGND$} -ground
  add_global_connection -net {VSS} -inst_pattern {.*} -pin_pattern {^VNB$}
  global_connect
  set_voltage_domain -name {CORE} -power {VDD} -ground {VSS}
  define_pdn_grid -name {grid} -voltage_domains {CORE} -pins {met5}
  add_pdn_stripe -grid {grid} -layer {met1} -width {0.48} -pitch {5.44} -offset {0} -followpins
  add_pdn_stripe -grid {grid} -layer {met4} -width {1.600} -pitch $m4_pitch -offset [expr {$m4_pitch/4.0}]
  add_pdn_stripe -grid {grid} -layer {met5} -width {1.600} -pitch $m5_pitch -offset [expr {$m5_pitch/4.0}]
  add_pdn_connect -grid {grid} -layers {met1 met4}
  add_pdn_connect -grid {grid} -layers {met4 met5}
}
pdngen
tstamp pdn

# ---------------------------------------------------------------- placement
set_pin_length -hor_length [envd PIN_LEN 1.0] -ver_length [envd PIN_LEN 1.0]
# Keep top/bottom pins away from met4 straps that reach the die edge: their
# via stacks onto the edge rails would touch or crowd a pin.
set pin_excl {}
set dbu [[ord::get_db_block] getDbUnitsPerMicron]
set die_top [expr {[[[ord::get_db_block] getDieArea] yMax] / double($dbu)}]
foreach net [[ord::get_db_block] getNets] {
  if {[$net getSigType] ni {POWER GROUND}} continue
  foreach sw [$net getSWires] {
    foreach sb [$sw getWires] {
      if {[$sb isVia] || [[$sb getTechLayer] getName] ne "met4"} continue
      set a [expr {max(0.0, [$sb xMin]/double($dbu) - 0.7)}]
      set b [expr {min($die_w, [$sb xMax]/double($dbu) + 0.7)}]
      if {[$sb yMin]/double($dbu) < 1.0}          { lappend pin_excl -exclude bottom:$a-$b }
      if {[$sb yMax]/double($dbu) > $die_top - 1.0} { lappend pin_excl -exclude top:$a-$b }
    }
  }
}
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) -random -random_seed $seed {*}$pin_excl
global_placement -skip_io -density $dens -disable_pin_density_adjust
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) {*}$pin_excl
global_placement -density $dens -random_seed $seed -disable_pin_density_adjust
tstamp gpl
estimate_parasitics -placement
repair_design -slew_margin 20 -cap_margin 20
detailed_placement
optimize_mirroring

if {$do_cts} {
  clock_tree_synthesis -root_buf sky130_fd_sc_hd__clkbuf_4 -buf_list {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8}
  set_propagated_clock [all_clocks]
  detailed_placement
} else {
  set_propagated_clock [all_clocks]
}
estimate_parasitics -placement
if {$do_rt} {
  rtiming -setup -hold -skip_last_gasp {*}$rt_args
  if {[envd RT_IDEAL 0]} {
    # Also repair against ideal clocks: gated registers see the ICG delay only
    # with propagated clocks, and timing is judged in both views.
    unset_propagated_clock [all_clocks]
    rtiming -setup -skip_last_gasp {*}$rt_args
    set_propagated_clock [all_clocks]
    rtiming -setup -hold -skip_last_gasp {*}$rt_args
  }
  detailed_placement
}
tstamp rsz
check_placement
global_connect

# ---------------------------------------------------------------- routing
source $P/fastroute.tcl
# Dense placements can overflow with the default 20% adjustment; retry with less.
foreach adj [list [envd GRT_ADJ 0.2] 0.1 0.0] {
  set_global_routing_layer_adjustment $::env(MIN_ROUTING_LAYER)-$::env(MAX_ROUTING_LAYER) $adj
  if {![catch {global_route -congestion_iterations 50} err]} break
  puts "global_route failed at adjustment $adj: $err"
  if {$adj == 0.0} { error $err }
}
tstamp grt
estimate_parasitics -global_routing
repair_design -slew_margin 10 -cap_margin 10
if {$do_rt} {
  if {[envd POST_GRT_SETUP 0]} {
    rtiming -setup -hold -skip_last_gasp {*}$rt_args
  } else {
    repair_timing -hold -skip_last_gasp
  }
}
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3
detailed_placement
check_placement
global_route -start_incremental
global_route -end_incremental
tstamp grt2
detailed_route -output_drc [file join $out_dir 5_route_drc.rpt] -verbose [envd DRT_VERBOSE 0] {*}[expr {[envd DRT_END_ITER 0] > 0 ? [list -droute_end_iter [envd DRT_END_ITER 0]] : {}}]

tstamp drt
# Extend each port's routed wire across its whole pin shape so the pin label
# (at the pin centre) always lands on drawn metal.
foreach bt [[ord::get_db_block] getBTerms] {
  set net [$bt getNet]
  if {[$net getSigType] ni {SIGNAL CLOCK}} continue
  set w [$net getWire]
  if {$w eq "NULL"} continue
  foreach bp [$bt getBPins] {
    foreach box [$bp getBoxes] {
      set l [$box getTechLayer]
      set x0 [$box xMin]; set x1 [$box xMax]; set y0 [$box yMin]; set y1 [$box yMax]
      set hw [expr {[$l getWidth]/2}]
      if {($x1-$x0) >= ($y1-$y0)} {
        set c [expr {($y0+$y1)/2}]
        set pa [list [expr {$x0+$hw}] $c]; set pb [list [expr {$x1-$hw}] $c]
      } else {
        set c [expr {($x0+$x1)/2}]
        set pa [list $c [expr {$y0+$hw}]]; set pb [list $c [expr {$y1-$hw}]]
      }
      set enc [odb::dbWireEncoder]
      $enc append $w
      $enc newPath $l ROUTED
      $enc addPoint {*}$pa
      $enc addPoint {*}$pb
      $enc end
    }
  }
}

filler_placement $::env(FILL_CELLS)
global_connect
check_placement

check_antennas -report_file [file join $out_dir 6_antenna.rpt]
write_db  [file join $out_dir 6_final.odb]
write_def [file join $out_dir 6_final.def]
write_verilog [file join $out_dir 6_final.v]
tstamp done
puts "FLOW DONE"
