# /app/flow/flow.tcl -- OpenROAD place-and-route of montprod on sky130hd.
#   openroad -exit /app/flow/flow.tcl
# Env knobs (all optional):
#   FLOW_NETLIST (default /app/out/1_synth.v)   FLOW_OUT (default /app/out)
#   FLOW_UTIL core utilization percent (48)            FLOW_DENSITY gpl density (0.58)
#   FLOW_HOLD_MARGIN (0.05)                      FLOW_SETUP (1: run setup repair)
#   FLOW_DRV_MARGIN slew/cap repair margin percent (10)   FLOW_CLK_WL clock root wire segment um (105)
#   FLOW_GPL_ARGS (-timing_driven -keep_resize_below_overflow 0: timing-driven
#   placement whose resizer changes are not kept)
source /app/pdk/setup.tcl
source /app/flow/cells.tcl

proc envd {name def} { expr {[info exists ::env($name)] ? $::env($name) : $def} }
set netlist  [envd FLOW_NETLIST /app/out/1_synth.v]
set outdir   [envd FLOW_OUT /app/out]
set util     [envd FLOW_UTIL 48]
set density  [envd FLOW_DENSITY 0.58]
set hold_mgn [envd FLOW_HOLD_MARGIN 0.05]
set do_setup [envd FLOW_SETUP 1]
set ant_margin [envd FLOW_ANT_MARGIN 20]
set max_wl [envd FLOW_MAX_WL 0]
set drv_mgn [envd FLOW_DRV_MARGIN 10]
file mkdir $outdir

set_thread_count [envd FLOW_THREADS 16]

edb_read_lefs
edb_read_libs
read_verilog $netlist
link_design montprod
read_sdc [envd FLOW_SDC /app/constraint.sdc]
source $::env(PLATFORM_DIR)/setRC.tcl

set dont_use [concat $::env(DONT_USE_CELLS) $::env(LVS_BAD_CELLS)]
set_dont_use $dont_use

# ---------------- floorplan ----------------
initialize_floorplan -utilization $util -aspect_ratio 1.0 -core_space 4 \
  -site $::env(PLACE_SITE)
source $::env(PLATFORM_DIR)/make_tracks.tcl
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) \
  -min_distance 2 -corner_avoidance 10
source $::env(PLATFORM_DIR)/tapcell.tcl
source $::env(PLATFORM_DIR)/pdn.tcl
pdngen

# ---------------- placement ----------------
# keep the buffers that give each output port its own net (one net with two
# BTerms would short the ports in LVS)
set port_bufs [dict create]
foreach inst [[ord::get_db_block] getInsts] {
  if {![string match "*__buf_*" [[$inst getMaster] getName]]} continue
  if {[llength [[[$inst findITerm X] getNet] getBTerms]] > 0} {
    dict lappend port_bufs [[[$inst findITerm A] getNet] getName] [$inst getName]
  }
}
set keep {}
dict for {nn insts} $port_bufs {
  set nb [llength [[[ord::get_db_block] findNet $nn] getBTerms]]
  if {$nb + [llength $insts] >= 2} { lappend keep {*}$insts }
}
foreach n $keep { set_dont_touch [get_cells $n] }
remove_buffers
foreach n $keep { unset_dont_touch [get_cells $n] }
global_placement -density $density -pad_left 1 -pad_right 1 {*}[envd FLOW_GPL_ARGS {-timing_driven -keep_resize_below_overflow 0}]
# re-place pins near their logic
place_pins -hor_layers $::env(IO_PLACER_H) -ver_layers $::env(IO_PLACER_V) \
  -min_distance 2 -corner_avoidance 10
estimate_parasitics -placement
repair_design -slew_margin $drv_mgn -cap_margin $drv_mgn {*}[expr {$max_wl > 0 ? [list -max_wire_length $max_wl] : {}}]
repair_tie_fanout -separation 2 {*}[list sky130_fd_sc_hd__conb_1/HI]
repair_tie_fanout -separation 2 {*}[list sky130_fd_sc_hd__conb_1/LO]
detailed_placement
if {$do_setup} {
  estimate_parasitics -placement
  repair_timing -setup -skip_last_gasp
  detailed_placement
}

# ---------------- CTS ----------------
# each gated clock spans the die (one bit per datapath slice) and is driven by
# a strong ICG directly: hide the gated nets from CTS so it builds only the
# root tree to registers and ICGs
set icg_out {}
foreach inst [[ord::get_db_block] getInsts] {
  if {![string match "*dlclkp*" [[$inst getMaster] getName]]} continue
  set it [$inst findITerm GCLK]
  lappend icg_out [list $it [$it getNet]]
  $it disconnect
}
clock_tree_synthesis {*}[envd FLOW_CTS_ARGS {-root_buf sky130_fd_sc_hd__clkbuf_8 -buf_list {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8} -sink_clustering_enable}]
foreach p $icg_out { lassign $p it net; $it connect $net }
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_clock_nets
# the wire from the clock port to the root buffer is an antenna risk: split it
# here, where hold repair still sees the added latency (every sink gets the same
# number of extra buffers)
proc split_clk_root {seg} {
  set block [ord::get_db_block]
  set net [$block findNet clk]
  set bt [lindex [$net getBTerms] 0]
  set pb [$bt getBBox]
  set x0 [$pb xMin]; set y0 [$pb yMin]
  set dbu [[ord::get_db_tech] getDbUnitsPerMicron]
  set sinks [$net getITerms]
  # the farthest sink sets the length
  set len 0; set far ""
  foreach it $sinks {
    set b [[$it getInst] getBBox]
    set d [expr {abs([$b xMin]-$x0)+abs([$b yMin]-$y0)}]
    if {$d > $len} { set len $d; set far $b }
  }
  set n [expr {int(ceil(double($len)/$dbu/$seg))-1}]
  puts "clk root wire [expr {$len/$dbu}] um: $n buffers"
  if {$n <= 0} return
  set m [[ord::get_db] findMaster sky130_fd_sc_hd__clkbuf_16]
  set prev $net
  for {set i 1} {$i <= $n} {incr i} {
    set inst [odb::dbInst_create $block $m clkroot_$i]
    set out [odb::dbNet_create $block clkroot_${i}_n]
    $out setSigType CLOCK
    [$inst findITerm A] connect $prev
    [$inst findITerm X] connect $out
    $inst setLocation [expr {$x0+([$far xMin]-$x0)*$i/($n+1)}] [expr {$y0+([$far yMin]-$y0)*$i/($n+1)}]
    $inst setPlacementStatus PLACED
    set prev $out
  }
  foreach it $sinks { $it disconnect; $it connect $prev }
}
split_clk_root [envd FLOW_CLK_WL 105]
# the long nets at the top of the tree end on these buffers: more gate area keeps
# the wires inside the antenna limit without adding a stage later
foreach inst [[ord::get_db_block] getInsts] {
  if {[regexp {^clkbuf_(0_|regs_|[0-9]+_[0-9]+__f_)} [$inst getName]]} {
    $inst swapMaster [[ord::get_db] findMaster sky130_fd_sc_hd__clkbuf_16]
  }
}
detailed_placement
estimate_parasitics -placement
if {$do_setup} { repair_timing -setup -skip_last_gasp }
repair_timing -hold -hold_margin $hold_mgn
detailed_placement
check_placement -verbose

# ---------------- routing ----------------
source $::env(PLATFORM_DIR)/fastroute.tcl
if {[envd FLOW_SIG_LAYERS ""] ne ""} { set_routing_layers -signal [envd FLOW_SIG_LAYERS ""] }
# less met1 in the guides: long met1 runs are the usual antenna violators
set_global_routing_layer_adjustment met1 [envd FLOW_M1_ADJ 0.6]
global_route -congestion_iterations 50 -verbose
estimate_parasitics -global_routing
repair_design -slew_margin $drv_mgn -cap_margin $drv_mgn {*}[expr {$max_wl > 0 ? [list -max_wire_length $max_wl] : {}}]
repair_timing -hold -hold_margin $hold_mgn
detailed_placement
global_route -start_incremental
global_route -end_incremental
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -jumper_only -ratio_margin $ant_margin
detailed_placement
check_placement -verbose

proc droute {outdir} {
  detailed_route -output_drc $outdir/5_route_drc.rpt -droute_end_iter 64 -verbose 1
}
droute $outdir
write_db $outdir/5_route.odb
set ant_iter 0
while {[check_antennas] && $ant_iter < 5} {
  repair_antennas sky130_fd_sc_hd__diode_2 -jumper_only -ratio_margin $ant_margin -allow_congestion
  detailed_placement
  droute $outdir
  incr ant_iter
}

# Nets the jumper repair cannot fix: put a buffer next to the port (or driver) so
# the long wire is no longer the antenna of a small gate alone.  No diodes: the
# LVS deck does not extract them.
# dict: violating net -> its violating sink pins (inst/pin)
proc antenna_nets {rpt} {
  set f [open $rpt]; set nets [dict create]; set net ""; set pin ""
  foreach l [split [read $f] "\n"] {
    if {[regexp {^Net: (\S+)} $l -> n]} { set net $n }
    if {[regexp {^\s+Pin:\s+(\S+)} $l -> p]} { set pin $p }
    if {[string match "*VIOLATED*" $l]} {
      if {![dict exists $nets $net] || [lsearch -exact [dict get $nets $net] $pin] < 0} {
        dict lappend nets $net $pin
      }
    }
  }
  close $f
  return $nets
}
# nearest free row gap, so that nothing already routed has to move
proc eco_place {block inst x y} {
  set master [$inst getMaster]
  set w [$master getWidth]
  set best ""
  set bestd 1e12
  set rows {}
  foreach r [$block getRows] {
    lappend rows [list [expr {abs([[$r getBBox] yMin] - $y)}] $r]
  }
  foreach it [lrange [lsort -integer -index 0 $rows] 0 7] {
    set r [lindex $it 1]
    set rb [$r getBBox]
    set site [[$r getSite] getWidth]
    set org [lindex [$r getOrigin] 0]
    set occ {}
    foreach i [$block getInsts] {
      if {$i eq $inst || ![$i isPlaced]} continue
      set b [$i getBBox]
      if {[$b yMax] <= [$rb yMin] || [$b yMin] >= [$rb yMax]} continue
      lappend occ [list [$b xMin] [$b xMax]]
    }
    set prev [$rb xMin]
    foreach o [concat [lsort -integer -index 0 $occ] [list [list [$rb xMax] [$rb xMax]]]] {
      lassign $o a b2
      set lo [expr {$org + int(ceil(double($prev - $org) / $site)) * $site}]
      set hi [expr {$org + int(floor(double($a - $w - $org) / $site)) * $site}]
      if {$hi >= $lo} {
        set cx [expr {$x < $lo ? $lo : ($x > $hi ? $hi : ($org + (($x - $org) / $site) * $site))}]
        set d [expr {abs($cx - $x) + abs([$rb yMin] - $y)}]
        if {$d < $bestd} { set bestd $d; set best [list $cx [$rb yMin] [$r getOrient]] }
      }
      if {$b2 > $prev} { set prev $b2 }
    }
  }
  lassign $best bx by orient
  $inst setOrient $orient
  $inst setLocation $bx $by
  $inst setPlacementStatus PLACED
}
proc eco_buffer {block master net i pins} {
  set name "eco_ant_$i"
  set int [odb::dbNet_create $block "${name}_n"]
  $int setSigType [$net getSigType]
  set buf [odb::dbInst_create $block $master $name]
  set driver ""
  foreach it [$net getITerms] { if {[$it isOutputSignal]} { set driver $it } }
  set bt [lindex [$net getBTerms] 0]
  if {$bt ne "" && [$bt getIoType] eq "INPUT"} {
    # gates move behind the buffer; the port wire keeps just the buffer input
    foreach it [$net getITerms] { $it disconnect; $it connect $int }
    [$buf findITerm A] connect $net
    [$buf findITerm X] connect $int
    set box [$bt getBBox]
  } elseif {$bt ne ""} {
    # output: the port wire ends on the buffer output, gates stay on the driver
    $driver disconnect
    foreach it [$net getITerms] { $it disconnect; $it connect $int }
    $driver connect $int
    [$buf findITerm A] connect $int
    [$buf findITerm X] connect $net
    set box [[$driver getInst] getBBox]
  } else {
    # internal net: the violating sinks move behind a buffer placed between
    # them and the driver (on a clock net all of them, so that every sink
    # keeps the same number of buffers from the root)
    set sinks {}
    foreach p $pins {
      set k [string last / $p]
      set i [$block findInst [string range $p 0 [expr {$k - 1}]]]
      if {$i ne "NULL"} { lappend sinks [$i findITerm [string range $p [expr {$k + 1}] end]] }
    }
    if {[llength $sinks] == 0 || [$net getSigType] eq "CLOCK"} {
      set sinks {}
      foreach it [$net getITerms] { if {$it ne $driver} { lappend sinks $it } }
    }
    foreach it $sinks { $it disconnect; $it connect $int }
    [$buf findITerm A] connect $net
    [$buf findITerm X] connect $int
    # halfway from the driver: a wire too long for any one gate gets split
    set sb [[[lindex $sinks 0] getInst] getBBox]
    set db [[$driver getInst] getBBox]
    eco_place $block $buf [expr {([$sb xMin] + [$db xMin]) / 2}] [expr {([$sb yMin] + [$db yMin]) / 2}]
    return
  }
  eco_place $block $buf [$box xMin] [$box yMin]
}
# refresh the legalizer's view (filler placement uses it); legal cells stay put,
# anything that does move gets unrouted too; then route what has no wires
proc eco_reroute {block outdir} {
  set loc [dict create]
  foreach inst [$block getInsts] { dict set loc $inst [$inst getLocation] }
  detailed_placement
  foreach inst [$block getInsts] {
    if {[dict get $loc $inst] eq [$inst getLocation]} continue
    puts "ECO moved [$inst getName]"
    foreach it [$inst getITerms] {
      set nn [$it getNet]
      if {$nn eq "NULL" || [$nn isSpecial]} continue
      set wire [$nn getWire]
      if {$wire ne "NULL"} { odb::dbWire_destroy $wire }
    }
  }
  global_route -congestion_iterations 50
  droute $outdir
}
# a wire-level hold repair after the ECOs (they can move clock arrival): the nets
# of the buffers it adds are unrouted and rerouted like the ECO nets.  Returns
# the number of cells added.
proc post_route_hold {block outdir mgn} {
  set known [dict create]
  foreach inst [$block getInsts] { dict set known [$inst getName] 1 }
  estimate_parasitics -global_routing
  repair_timing -hold -hold_margin $mgn
  set added 0
  foreach inst [$block getInsts] {
    if {[dict exists $known [$inst getName]]} continue
    incr added
    foreach it [$inst getITerms] {
      set nn [$it getNet]
      if {$nn eq "NULL" || [$nn isSpecial]} continue
      set wire [$nn getWire]
      if {$wire ne "NULL"} { odb::dbWire_destroy $wire }
    }
  }
  if {$added > 0} { eco_reroute $block $outdir }
  return $added
}
set eco_i 0
for {set round 0} {$round < 3} {incr round} {
for {set pass 0} {$pass < 6} {incr pass} {
  check_antennas -report_file $outdir/antenna.rpt
  set bad [antenna_nets $outdir/antenna.rpt]
  if {[dict size $bad] == 0} break
  puts "ANTENNA ECO pass $pass: $bad"
  set block [ord::get_db_block]
  set buf1 [[ord::get_db] findMaster sky130_fd_sc_hd__buf_1]
  set cbuf [[ord::get_db] findMaster sky130_fd_sc_hd__clkbuf_16]
  dict for {n pins} $bad {
    set net [$block findNet $n]
    eco_buffer $block [expr {[$net getSigType] eq "CLOCK" ? $cbuf : $buf1}] $net [incr eco_i] $pins
    # unroute just the two nets of the split; a full global route (incremental
    # GRT leaves disconnected guides) then lets DRT route only those
    foreach nn [list $net [$block findNet "eco_ant_${eco_i}_n"]] {
      set wire [$nn getWire]
      if {$wire ne "NULL"} { odb::dbWire_destroy $wire }
    }
  }
  eco_reroute $block $outdir
}
if {[post_route_hold [ord::get_db_block] $outdir $hold_mgn] == 0} break
}
check_antennas -report_file $outdir/antenna.rpt

# fillers (do not touch routing)
filler_placement $::env(FILL_CELLS)
check_placement
global_connect

# written before RCX: extract_parasitics reorders the wires and drops DRT patches
write_db $outdir/6_final.odb
write_def $outdir/6_final.def
write_verilog $outdir/6_final.v

# ---------------- reports ----------------
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $::env(RCX_RULES)
write_spef $outdir/6_final.spef
read_spef $outdir/6_final.spef
report_checks -path_delay max -format full_clock_expanded -fields {slew cap} -digits 3 > $outdir/report_max.txt
report_checks -path_delay min -digits 3 > $outdir/report_min.txt
report_check_types -max_slew -max_capacitance -max_fanout -violators > $outdir/report_drv.txt
report_worst_slack -max -digits 3
report_worst_slack -min -digits 3
report_design_area

puts "FLOW DONE"
