# Buffer port-driven nets that still violate antenna rules after detailed
# routing: a buf_1 next to the port pin makes the long wire diffusion-driven.
proc ant_violating_nets {rpt} {
  global ant_viol_pins
  check_antennas -report_file $rpt
  set nets {}; set cur ""; set pin ""
  set ant_viol_pins {}
  set f [open $rpt]
  while {[gets $f line] >= 0} {
    if {[regexp {^Net:\s+(\S+)} $line -> n]} { set cur $n }
    if {[regexp {^\s+Pin:\s+(\S+)} $line -> p]} { set pin $p }
    if {[string match "*VIOLATED*" $line]} {
      if {[lsearch -exact $nets $cur] < 0} { lappend nets $cur }
      if {[lsearch -exact $ant_viol_pins $pin] < 0} { lappend ant_viol_pins $pin }
    }
  }
  close $f
  return $nets
}
proc ant_buffer_ports {nets} {
  set blk [ord::get_db_block]
  set core [$blk getCoreArea]
  global antfix_id
  if {![info exists antfix_id]} { set antfix_id 0 }
  set n 0
  foreach name $nets {
    set net [$blk findNet $name]
    if {$net eq "NULL"} continue
    if {[llength [$net getBTerms]] == 0} { incr n [ant_buffer_loads $net]; continue }
    set bb [[lindex [$net getBTerms] 0] getBBox]
    set x [expr {([$bb xMin] + [$bb xMax]) / 2}]
    set y [expr {([$bb yMin] + [$bb yMax]) / 2}]
    set x [expr {min(max($x, [$core xMin] + 2000), [$core xMax] - 6000)}]
    set y [expr {min(max($y, [$core yMin] + 3000), [$core yMax] - 3000)}]
    set loc [list [ord::dbu_to_microns $x] [ord::dbu_to_microns $y]]
    puts "antfix: buffering $name at $loc"
    set buf [insert_buffer -net $name -buffer_cell sky130_fd_sc_hd__buf_1 -location $loc \
               -buffer_name antbuf_$antfix_id -net_name antnet_$antfix_id]
    ant_place_free [sta::sta_to_db_inst $buf] $x $y
    incr n; incr antfix_id
  }
  return $n
}

# Internal net: drive each violating gate pin from a buf_8 placed beside it,
# so the long wire island sees the buffer's large input gate area instead.
proc ant_buffer_loads {net} {
  global ant_viol_pins antfix_id
  set n 0
  foreach it [$net getITerms] {
    set pname "[[$it getInst] getName]/[[$it getMTerm] getName]"
    if {[lsearch -exact $ant_viol_pins $pname] < 0} continue
    lassign [$it getAvgXY] ok x y
    if {!$ok} { set bb [[$it getInst] getBBox]; set x [$bb xMin]; set y [$bb yMin] }
    set loc [list [ord::dbu_to_microns $x] [ord::dbu_to_microns $y]]
    puts "antfix: buffering load $pname at $loc"
    set buf [insert_buffer -net [$net getName] -load_pins [list [get_pins $pname]] \
               -buffer_cell sky130_fd_sc_hd__buf_8 -location $loc \
               -buffer_name antbuf_$antfix_id -net_name antnet_$antfix_id]
    ant_place_free [sta::sta_to_db_inst $buf] $x $y
    incr n; incr antfix_id
  }
  return $n
}

# Put inst on the free row gap closest to (x, y) so no other cell moves
# (keeps the existing routing valid for incremental global/detail route).
proc ant_place_free {inst x y} {
  set blk [ord::get_db_block]
  set w [[$inst getMaster] getWidth]
  set best {}
  foreach row [$blk getRows] {
    set rb [$row getBBox]
    set ry [$rb yMin]
    set dy [expr {abs($ry - $y)}]
    if {$best ne "" && $dy > [lindex $best 0]} continue
    set site [[$row getSite] getWidth]
    set occ {}
    foreach o [$blk getInsts] {
      if {$o eq $inst} continue
      set ob [$o getBBox]
      if {[$ob yMin] <= $ry && [$ob yMax] > $ry} { lappend occ [list [$ob xMin] [$ob xMax]] }
    }
    set occ [lsort -integer -index 0 $occ]
    set cur [$rb xMin]
    lappend occ [list [$rb xMax] [$rb xMax]]
    foreach iv $occ {
      lassign $iv a b
      if {$a - $cur >= $w} {
        set px [expr {min(max($x, $cur), $a - $w)}]
        set px [expr {[$rb xMin] + (($px - [$rb xMin]) / $site) * $site}]
        if {$px < $cur} { set px [expr {$px + $site}] }
        if {$px + $w <= $a} {
          set d [expr {$dy + abs($px - $x)}]
          if {$best eq "" || $d < [lindex $best 0]} { set best [list $d $px $ry [$row getOrient]] }
        }
      }
      set cur [expr {max($cur, $b)}]
    }
  }
  lassign $best d px py orient
  $inst setOrient $orient
  $inst setLocation $px $py
  $inst setPlacementStatus PLACED
  puts "antfix: [$inst getName] at [ord::dbu_to_microns $px] [ord::dbu_to_microns $py] $orient"
}
