# /app/flow/flow.tcl — OpenROAD place-and-route for wb_adapter on sky130hd.
#   openroad -exit /app/flow/flow.tcl
# Knobs (environment, optional): FP_UTIL, FP_ASPECT, FP_CORE_SPACE, GPL_DENSITY,
# GPL_ITER, CK_SHRINK, BUF_PULL, USE_CTS, REPAIR_SETUP (0 none, 1 full, 2 sizing only),
# OUT_DIR, NETLIST.
source /app/pdk/setup.tcl

proc knob {name default} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $default
}
set out       [knob OUT_DIR /app/out]
set netlist   [knob NETLIST /app/out/1_synth.v]
set util      [knob FP_UTIL 55]
set aspect    [knob FP_ASPECT 1.0]
set cspace    [knob FP_CORE_SPACE 3.0]
set density   [knob GPL_DENSITY 0.70]
set gpl_iter  [knob GPL_ITER 1]
set ck_shrink [knob CK_SHRINK 0.4]
set buf_pull  [knob BUF_PULL 0.0]
set hold_target [knob HOLD_TARGET 0.025]
set hold_passes [knob HOLD_PASSES 5]
set hold_um_ns [knob HOLD_UM_NS 700]
set use_cts   [knob USE_CTS 0]
set rep_setup [knob REPAIR_SETUP 0]
file mkdir $out

edb_read_lefs
edb_read_libs
read_verilog $netlist
link_design wb_adapter
read_sdc /app/constraint.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)

# ---------------- floorplan ----------------
initialize_floorplan -utilization $util -aspect_ratio $aspect \
  -core_space $cspace -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

# ---------------- placement ----------------
# Clock gates sharing an enable are interchangeable: split their flops by
# placement into equal-size groups (recursive bisection), one gate per group
# at the group centroid.
proc rcb {items n} {
  if {$n <= 1} { return [list $items] }
  set xs [lsort -integer [lmap f $items {lindex $f 1}]]
  set ys [lsort -integer [lmap f $items {lindex $f 2}]]
  set idx [expr {[lindex $xs end] - [lindex $xs 0] >= [lindex $ys end] - [lindex $ys 0] ? 1 : 2}]
  set items [lsort -integer -index $idx $items]
  set n1 [expr {$n / 2}]
  set cut [expr {[llength $items] * $n1 / $n}]
  return [concat [rcb [lrange $items 0 [expr {$cut - 1}]] $n1] [rcb [lrange $items $cut end] [expr {$n - $n1}]]]
}
proc recluster {} {
  set blk [ord::get_db_block]
  array unset icgs
  foreach inst [$blk getInsts] {
    if {[string match *dlclkp* [[$inst getMaster] getName]]} {
      lappend icgs([[[$inst findITerm GATE] getNet] getName]) $inst
    }
  }
  foreach en [lsort [array names icgs]] {
    set ffs {}
    foreach icg $icgs($en) {
      foreach it [[[$icg findITerm GCLK] getNet] getITerms] {
        if {[$it isInputSignal]} {
          set bb [[$it getInst] getBBox]
          lappend ffs [list $it [expr {([$bb xMin] + [$bb xMax]) / 2}] [expr {([$bb yMin] + [$bb yMax]) / 2}]]
        }
      }
    }
    foreach icg $icgs($en) g [rcb $ffs [llength $icgs($en)]] {
      set gn [[$icg findITerm GCLK] getNet]
      set sx 0; set sy 0
      foreach f $g {
        set it [lindex $f 0]
        $it disconnect
        $it connect $gn
        incr sx [lindex $f 1]; incr sy [lindex $f 2]
      }
      set m [$icg getMaster]
      set n [llength $g]
      set cx [expr {$sx / $n}]; set cy [expr {$sy / $n}]
      $icg setLocation [expr {$cx - [$m getWidth] / 2}] [expr {$cy - [$m getHeight] / 2}]
      # contract the group towards its gate; legalization spreads it again
      foreach f $g {
        set ff [[lindex $f 0] getInst]
        set fm [$ff getMaster]
        $ff setLocation \
          [expr {int($cx + $::ck_shrink * ([lindex $f 1] - $cx)) - [$fm getWidth] / 2}] \
          [expr {int($cy + $::ck_shrink * ([lindex $f 2] - $cy)) - [$fm getHeight] / 2}]
      }
    }
  }
}
global_placement -skip_io -density $density
recluster
if {$gpl_iter} { global_placement -skip_io -incremental -density $density }
place_pins -min_distance 2 -min_distance_in_tracks -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V)
global_placement -density $density
recluster
detailed_placement
place_pins -min_distance 2 -min_distance_in_tracks -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V)
# Input delay buffers sit towards their pin: the long wire then is on the buffer
# output, adding to the delay that covers the gated clock latency.
if {$buf_pull > 0} {
  foreach inst [[ord::get_db_block] getInsts] {
    if {![string match *u_dly* [$inst getName]]} { continue }
    set pb [[lindex [[[$inst findITerm A] getNet] getBTerms] 0] getBBox]
    set ib [$inst getBBox]
    $inst setLocation \
      [expr {int([$ib xMin] + $buf_pull * ([$pb xMin] - [$ib xMin]))}] \
      [expr {int([$ib yMin] + $buf_pull * ([$pb yMin] - [$ib yMin]))}]
  }
}
estimate_parasitics -placement
repair_design
detailed_placement
optimize_mirroring
detailed_placement
# Bits short of hold take the delay from buffer load: the buffer moves away from
# its flop until the extra output wire covers the deficit.
if {$hold_target > -1} {
  set_propagated_clock [all_clocks]
  set blk [ord::get_db_block]
  set cb [$blk getCoreArea]
  for {set pass 0} {$pass < $hold_passes} {incr pass} {
    estimate_parasitics -placement
    set moved 0
    foreach inst [$blk getInsts] {
      if {![string match *u_dly* [$inst getName]]} { continue }
      foreach it [[[$inst findITerm X] getNet] getITerms] {
        if {[$it isInputSignal]} { set dit $it }
      }
      set ff [$dit getInst]
      set need [expr {$hold_target - [sta::endpoint_slack [get_pins [$ff getName]/D] core_clock min]}]
      if {$need <= 0} { continue }
      set fb [$ff getBBox]
      set ib [$inst getBBox]
      set fx [$fb xMin]; set fy [$fb yMin]
      set r [expr {abs([$ib xMin] - $fx) + abs([$ib yMin] - $fy) + int($need * $hold_um_ns * 1000)}]
      set best {}
      foreach {dx dy} [list $r 0 -$r 0 0 $r 0 -$r] {
        set x [expr {max([$cb xMin], min([$cb xMax] - [$ib getDX], $fx + $dx))}]
        set y [expr {max([$cb yMin], min([$cb yMax] - [$ib getDY], $fy + $dy))}]
        set short [expr {$r - abs($x - $fx) - abs($y - $fy)}]
        set edge [expr {min($x - [$cb xMin], [$cb xMax] - $x, $y - [$cb yMin], [$cb yMax] - $y)}]
        set cost [expr {$edge + 4 * $short}]
        if {$best eq {} || $cost < [lindex $best 0]} { set best [list $cost $x $y] }
      }
      $inst setLocation [lindex $best 1] [lindex $best 2]
      incr moved
    }
    puts "hold pass $pass moved $moved"
    if {$moved == 0} { break }
    detailed_placement
  }
  # the input pins follow the buffers; the input wire would be an antenna otherwise
  place_pins -min_distance 2 -min_distance_in_tracks -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V)
}

# ---------------- clock ----------------
if {$use_cts} {
  clock_tree_synthesis -root_buf sky130_fd_sc_hd__clkbuf_16 \
    -buf_list {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8 sky130_fd_sc_hd__clkbuf_16}
  set_propagated_clock [all_clocks]
  estimate_parasitics -placement
  repair_clock_nets
  detailed_placement
} else {
  set_propagated_clock [all_clocks]
}
if {$rep_setup} {
  estimate_parasitics -placement
  if {$rep_setup == 2} {
    # gate sizing only: the netlist structure is hand-built
    repair_timing -setup -repair_tns 100 -skip_buffering -skip_gate_cloning -skip_buffer_removal
  } else {
    repair_timing -setup -repair_tns 100
  }
  detailed_placement
}
estimate_parasitics -placement
repair_timing -hold -hold_margin 0.02
detailed_placement
check_placement
# resizer-inserted buffers need their supply pins tied as well
global_connect
write_db $out/4_place.odb

# ---------------- routing ----------------
source $::env(PLATFORM_DIR)/fastroute.tcl
global_route -congestion_iterations 50
estimate_parasitics -global_routing
report_worst_slack -max
detailed_route -droute_end_iter 64 -verbose 1 -output_drc $out/5_route_drc.rpt
if {[check_antennas] > 0} {
  repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3
  detailed_route -droute_end_iter 64 -verbose 0
  check_antennas
}

write_db $out/5_route.odb

# ---------------- finish ----------------
# Cover every IO pin shape with a same-net wire so the pin label lands on
# drawn metal (the router may only touch the pin partially).
foreach bt [[ord::get_db_block] getBTerms] {
  set net [$bt getNet]
  if {[$net isSpecial]} { continue }
  set wire [$net getWire]
  set enc [odb::dbWireEncoder]
  $enc append $wire
  foreach bp [$bt getBPins] {
    foreach b [$bp getBoxes] {
      set l [$b getTechLayer]
      set x1 [$b xMin]; set y1 [$b yMin]; set x2 [$b xMax]; set y2 [$b yMax]
      $enc newPath $l ROUTED
      if {$x2 - $x1 < $y2 - $y1} {
        set h [expr {($x2 - $x1) / 2}]; set xc [expr {$x1 + $h}]
        $enc addPoint $xc [expr {$y1 + $h}]
        $enc addPoint $xc [expr {$y2 - $h}]
      } else {
        set h [expr {($y2 - $y1) / 2}]; set yc [expr {$y1 + $h}]
        $enc addPoint [expr {$x1 + $h}] $yc
        $enc addPoint [expr {$x2 - $h}] $yc
      }
    }
  }
  $enc end
}
filler_placement $::env(FILL_CELLS)
check_placement
global_connect
write_db $out/6_final.odb
write_def $out/6_final.def
write_verilog $out/6_final.v
puts "FLOW DONE"
