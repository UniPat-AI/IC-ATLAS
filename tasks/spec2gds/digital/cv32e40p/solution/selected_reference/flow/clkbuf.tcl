# clkbuf.tcl — one-level clock buffering, done by hand instead of CTS.
# Every sink of a split net sits exactly one cell deeper than before, so the
# zero-delay gate-level simulation keeps its event ordering (a CTS tree with
# unequal depths races there), while the wire/slew load of a ~500-sink clk_i
# net is broken up into compact clusters.
#   split_net_port  : net driven by a port   -> one buffer per cluster
#   split_net_clone : net driven by a cell   -> the driver (e.g. an ICG) is
#                     cloned once per extra cluster, inputs shared

# recursive median bisection of {x y iterm} triples into 2^levels clusters
proc cb_bisect {pts levels} {
  if {$levels == 0 || [llength $pts] < 2} { return [list $pts] }
  set xs [lmap p $pts {lindex $p 0}]; set ys [lmap p $pts {lindex $p 1}]
  set dx [expr {[tcl::mathfunc::max {*}$xs] - [tcl::mathfunc::min {*}$xs]}]
  set dy [expr {[tcl::mathfunc::max {*}$ys] - [tcl::mathfunc::min {*}$ys]}]
  set k [expr {$dx >= $dy ? 0 : 1}]
  set s [lsort -real -index $k $pts]
  set h [expr {[llength $s] / 2}]
  return [concat [cb_bisect [lrange $s 0 [expr {$h - 1}]] [expr {$levels - 1}]] \
                 [cb_bisect [lrange $s $h end] [expr {$levels - 1}]]]
}

proc cb_sinks {net} {
  set pts {}
  foreach it [$net getITerms] {
    if {[$it isOutputSignal]} continue
    set inst [$it getInst]
    set b [$inst getBBox]
    lappend pts [list [expr {([$b xMin] + [$b xMax]) / 2}] [expr {([$b yMin] + [$b yMax]) / 2}] $it]
  }
  return $pts
}

proc cb_levels {n max_sinks} {
  set l 0
  while {($n >> $l) > $max_sinks} { incr l }
  return $l
}

proc cb_centroid {cl} {
  set sx 0; set sy 0
  foreach p $cl { incr sx [lindex $p 0]; incr sy [lindex $p 1] }
  return [list [expr {$sx / [llength $cl]}] [expr {$sy / [llength $cl]}]]
}

proc cb_place {inst xy} {
  set m [$inst getMaster]
  $inst setLocation [expr {[lindex $xy 0] - [$m getWidth] / 2}] [expr {[lindex $xy 1] - [$m getHeight] / 2}]
  $inst setPlacementStatus PLACED
}

proc split_net_port {netname bufmaster max_sinks} {
  set blk [ord::get_db_block]
  set net [$blk findNet $netname]
  set master [[ord::get_db] findMaster $bufmaster]
  set pts [cb_sinks $net]
  set lv [cb_levels [llength $pts] $max_sinks]
  set i 0
  foreach cl [cb_bisect $pts $lv] {
    set b [odb::dbInst_create $blk $master "clkbuf_${netname}_$i"]
    set nn [odb::dbNet_create $blk "${netname}_buf$i"]
    $nn setSigType CLOCK
    foreach p $cl { set it [lindex $p 2]; $it disconnect; $it connect $nn }
    [$b findITerm A] connect $net
    [$b findITerm X] connect $nn
    cb_place $b [cb_centroid $cl]
    incr i
  }
  puts "split_net_port $netname: [llength $pts] sinks -> $i x $bufmaster"
}

proc split_net_clone {netname max_sinks} {
  set blk [ord::get_db_block]
  set net [$blk findNet $netname]
  set drv ""
  foreach it [$net getITerms] { if {[$it isOutputSignal]} { set drv $it } }
  if {$drv eq ""} return
  set dinst [$drv getInst]
  set pts [cb_sinks $net]
  set lv [cb_levels [llength $pts] $max_sinks]
  if {$lv == 0} return
  set cls [cb_bisect $pts $lv]
  cb_place $dinst [cb_centroid [lindex $cls 0]]
  set i 0
  foreach cl [lrange $cls 1 end] {
    incr i
    set c [odb::dbInst_create $blk [$dinst getMaster] "[$dinst getName]_cl$i"]
    foreach it [$dinst getITerms] {
      set n [$it getNet]
      if {$n eq "NULL" || [$it isOutputSignal] || [$n getSigType] in {POWER GROUND}} continue
      [$c findITerm [[$it getMTerm] getName]] connect $n
    }
    set nn [odb::dbNet_create $blk "${netname}_cl$i"]
    $nn setSigType CLOCK
    foreach p $cl { set it [lindex $p 2]; $it disconnect; $it connect $nn }
    [$c findITerm [[$drv getMTerm] getName]] connect $nn
    cb_place $c [cb_centroid $cl]
  }
  puts "split_net_clone $netname: [llength $pts] sinks -> [expr {$i + 1}] x [[$dinst getMaster] getName]"
}

# split every clock-gate output net above max_sinks, then buffer clk_i
proc buffer_clocks {clk_port bufmaster max_port max_icg} {
  set blk [ord::get_db_block]
  foreach inst [$blk getInsts] {
    if {![string match "*dlclkp*" [[$inst getMaster] getName]]} continue
    set g [[$inst findITerm GCLK] getNet]
    if {$g ne "NULL" && [llength [$g getITerms]] - 1 > $max_icg} { split_net_clone [$g getName] $max_icg }
  }
  split_net_port $clk_port $bufmaster $max_port
}
