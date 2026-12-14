# /app/flow/array_place.tcl -- hand floorplan for the cam storage/compare array.
#
# Core = 80 rows x 880 sites.  CAM rows 0..15 live in the left half, 16..31
# in the right half; CAM row i (band b = i mod 16) owns placement rows
# 5b .. 5b+4, of which 5b+2 is left free for the per-row control cells
# (load enable, clock gates, quad nand4s) and buffers.  A half is four
# 100-site "quads";
# quad q of a CAM row holds bits 16q .. 16q+15, one nor4 group (4 bits) per
# array row:
#   T F0 X0 F1 X1 N T X2 F2 X3 F3   (T tap, F dfxtp, X xor2, N nor4)
# so compare_data[j] / write_data[j] are straight vertical lines, the nor4
# inputs are local, and each quad's nand4 sits on the middle row between its
# four nor4s.  The 80-site column between the halves (sites 400..479) holds the row hit
# flops (placed here, by band) and the priority/output logic (placed by
# global placement).

set ::ap_rows   80
set ::ap_qw     100
set ::ap_cols   [expr {8*$::ap_qw + 80}]
set ::ap_sw     0.46
set ::ap_rh     2.72
set ::ap_mx     4.6
set ::ap_my     5.44
set ::ap_center [expr {4*$::ap_qw}]
set ::ap_rhalf  [expr {$::ap_center + 80}]

proc ap_floorplan {} {
  set w [expr {$::ap_cols * $::ap_sw}]
  set h [expr {$::ap_rows * $::ap_rh}]
  set mx $::ap_mx
  set my $::ap_my
  initialize_floorplan -site $::env(PLACE_SITE) \
    -die_area  [list 0 0 [expr {$w + 2*$mx}] [expr {$h + 2*$my}]] \
    -core_area [list $mx $my [expr {$w + $mx}] [expr {$h + $my}]]
}

# quad layout (sites): tap at 0 and ap_t2; bits k=0,1 (F, X pairs) and the
# nor4 N packed left of the second tap, bits 2,3 packed right of it
set ::ap_t2   53
set ::ap_taps [list 0 $::ap_t2]

proc ap_rowinfo {} {
  set block [ord::get_db_block]
  set rows {}
  foreach r [$block getRows] {
    lappend rows [list [lindex [$r getOrigin] 1] [lindex [$r getOrigin] 0] [$r getOrient]]
  }
  set ::ap_row [lsort -integer -index 0 $rows]
  if {[llength $::ap_row] != $::ap_rows} {
    error "array_place: expected $::ap_rows rows, got [llength $::ap_row]"
  }
}

# place instance `name` at site column `col` of placement row `row`
proc ap_put {name col row status} {
  set block [ord::get_db_block]
  set inst [$block findInst $name]
  if {$inst eq "NULL"} { error "array_place: no instance $name" }
  lassign [lindex $::ap_row $row] y x0 orient
  $inst setOrient $orient
  $inst setLocation [expr {$x0 + round($col * $::ap_sw * 1000)}] $y
  $inst setPlacementStatus $status
}

proc ap_width {name} {
  set inst [[ord::get_db_block] findInst $name]
  return [expr {[[$inst getMaster] getWidth] / round($::ap_sw * 1000)}]
}

proc ap_taps {} {
  set block [ord::get_db_block]
  set master [[ord::get_db] findMaster $::env(TAP_CELL_NAME)]
  set cols {}
  foreach half [list 0 $::ap_rhalf] {
    for {set q 0} {$q < 4} {incr q} {
      foreach t $::ap_taps { lappend cols [expr {$half + $q*$::ap_qw + $t}] }
    }
  }
  lappend cols $::ap_center [expr {($::ap_center + $::ap_rhalf) / 2}] [expr {$::ap_cols - 1}]
  set n 0
  for {set r 0} {$r < $::ap_rows} {incr r} {
    foreach c $cols {
      set inst [odb::dbInst_create $block $master "TAP_${r}_$c"]
      ap_put "TAP_${r}_$c" $c $r FIRM
      incr n
    }
  }
  puts "array_place: $n tap cells"
}

# array row r (0..3) of band b -> placement row
proc ap_prow {b r} { return [expr {5*$b + [lindex {0 1 3 4} $r]}] }

proc ap_place_array {status} {
  set n 0
  for {set i 0} {$i < 32} {incr i} {
    set b [expr {$i % 16}]
    set base [expr {$i < 16 ? 0 : $::ap_rhalf}]
    for {set q 0} {$q < 4} {incr q} {
      set qx [expr {$base + $::ap_qw*$q}]
      for {set r 0} {$r < 4} {incr r} {
        set row [ap_prow $b $r]
        set left {}; set right {}
        for {set k 0} {$k < 4} {incr k} {
          set j [expr {16*$q + 4*$r + $k}]
          if {$j == 0} {
            set f r${i}_a; set x r${i}_x0
          } else {
            set f r${i}_s$j; set x r${i}_x$j
          }
          if {$k < 2} { lappend left $f $x } else { lappend right $x $f }
        }
        lappend left r${i}_n[expr {4*$q + $r}]
        set cur 1
        foreach name $left {
          ap_put $name [expr {$qx + $cur}] $row $status
          incr cur [ap_width $name]
          incr n
        }
        if {$cur > $::ap_t2} { error "array_place: left overflow row $i q$q r$r" }
        set cur [expr {$::ap_t2 + 1}]
        foreach name $right {
          ap_put $name [expr {$qx + $cur}] $row $status
          incr cur [ap_width $name]
          incr n
        }
        if {$cur > $::ap_qw} { error "array_place: right overflow row $i q$q r$r" }
      }
    }
  }
  # per-row clock gates and load enable on the free middle row of the band
  for {set i 0} {$i < 32} {incr i} {
    set b [expr {$i % 16}]
    set base [expr {$i < 16 ? 0 : $::ap_rhalf}]
    set row [expr {5*$b + 2}]
    ap_put r${i}_ck0 [expr {$base + $::ap_qw + 1}] $row $status
    ap_put r${i}_ck1 [expr {$base + 3*$::ap_qw + 1}] $row $status
    ap_put r${i}_e   [expr {$base + 2*$::ap_qw + 1}] $row $status
    # each quad's nand4 between its four nor4s (above and below)
    for {set q 0} {$q < 4} {incr q} {
      ap_put r${i}_o$q [expr {$base + $q*$::ap_qw + 42}] $row $status
    }
    incr n 7
  }
  # row hit nor4 + flop in the centre column: row b on the left edge of the
  # column, row b+16 on its right edge, both on the band's middle rows
  for {set b 0} {$b < 16} {incr b} {
    ap_put r${b}_m   [expr {$::ap_center + 1}]  [expr {5*$b + 1}] $status
    ap_put r${b}_h   [expr {$::ap_center + 1}]  [expr {5*$b + 2}] $status
    set i [expr {$b + 16}]
    ap_put r${i}_m   [expr {$::ap_rhalf - 1 - [ap_width r${i}_m]}] [expr {5*$b + 1}] $status
    ap_put r${i}_h   [expr {$::ap_rhalf - 1 - [ap_width r${i}_h]}] [expr {5*$b + 2}] $status
    incr n 4
  }
  puts "array_place: $n array cells placed"
}

proc ap_set_status {status} {
  foreach inst [[ord::get_db_block] getInsts] {
    if {[regexp {^r\d+_(s\d+|x\d+|a|n\d+|o\d|ck\d|e|m|h)$} [$inst getName]]} {
      $inst setPlacementStatus $status
    }
  }
}

# Outputs and clk at the centre of the bottom (rows 0..7, 16..23 and the
# summary outputs) or top (rows 8..15, 24..31) edge, next to the output column.
proc ap_pin_constraints {} {
  set cx [expr {$::ap_mx + ($::ap_center + $::ap_rhalf) / 2.0 * $::ap_sw}]
  set lo [expr {$cx - 70}]
  set hi [expr {$cx + 70}]
  set top {}
  set bot {clk write_busy match}
  for {set b 0} {$b < 5} {incr b} { lappend bot "match_addr\[$b\]" }
  for {set i 0} {$i < 32} {incr i} {
    if {$i % 16 < 8} { set l bot } else { set l top }
    lappend $l "match_many\[$i\]" "match_single\[$i\]"
  }
  set_io_pin_constraint -pin_names $bot -region bottom:$lo-$hi
  set_io_pin_constraint -pin_names $top -region top:$lo-$hi
}

# (unused with the hand-built clock tree)
# Move the clock pins of the instances matching `pattern` from their CTS
# leaf nets onto the net of the clk port.
proc ap_direct_clock {pattern} {
  set block [ord::get_db_block]
  set root [[$block findBTerm clk] getNet]
  set n 0
  foreach inst [$block getInsts] {
    if {![regexp $pattern [$inst getName]]} { continue }
    set it [$inst findITerm CLK]
    set old [$it getNet]
    $it disconnect
    $it connect $root
    incr n
    if {[llength [$old getITerms]] == 1} {
      # leaf net left with only its driver: drop the driver as well
      set drv [[lindex [$old getITerms] 0] getInst]
      puts "array_place: removing empty clock buffer [$drv getName]"
    }
  }
  puts "array_place: $n clock pins moved to the clk port net"
}
