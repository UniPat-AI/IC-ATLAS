# pinfix.tcl — post-route fixes on the I/O boundary, so the layout netlist
# extracted from the stream (labels sit at the pin-box centre and only attach
# to drawn metal) matches the schematic one:
#   name_port_nets : every port net carries the port name (remove_buffers /
#                    resizer can leave a port on a net named otherwise)
#   cover_pins     : a drawn wire segment over every pin box, joined to the
#                    net's routing (the router may only touch the box edge)

proc name_port_nets {} {
  set blk [ord::get_db_block]
  foreach bt [$blk getBTerms] {
    set net [$bt getNet]
    if {$net eq "NULL"} continue
    set name [$bt getName]
    if {[$net getName] eq $name || [llength [$net getBTerms]] != 1} continue
    if {[$blk findNet $name] ne "NULL"} {
      puts "name_port_nets: $name already used, port net [$net getName] kept"
      continue
    }
    $net rename $name
  }
}

proc cover_pins {} {
  set blk [ord::get_db_block]
  set n 0
  foreach bt [$blk getBTerms] {
    set net [$bt getNet]
    if {$net eq "NULL" || [$net getSigType] eq "POWER" || [$net getSigType] eq "GROUND"} continue
    foreach bp [$bt getBPins] {
      foreach box [$bp getBoxes] {
        set layer [$box getTechLayer]
        set x1 [$box xMin]; set y1 [$box yMin]; set x2 [$box xMax]; set y2 [$box yMax]
        # centre line along the long side, width = short side
        if {$x2 - $x1 >= $y2 - $y1} {
          set h [expr {($y2 - $y1) / 2}]
          set pa [list [expr {$x1 + $h}] [expr {$y1 + $h}]]
          set pb [list [expr {$x2 - $h}] [expr {$y1 + $h}]]
        } else {
          set h [expr {($x2 - $x1) / 2}]
          set pa [list [expr {$x1 + $h}] [expr {$y1 + $h}]]
          set pb [list [expr {$x1 + $h}] [expr {$y2 - $h}]]
        }
        set tmp [odb::dbNet_create $blk "__pinfix_tmp"]
        set tw [odb::dbWire_create $tmp]
        set enc [odb::dbWireEncoder]
        $enc begin $tw
        $enc newPath $layer ROUTED
        $enc addPoint {*}$pa
        $enc addPoint {*}$pb
        $enc end
        set w [$net getWire]
        if {$w eq "NULL"} {
          set w [odb::dbWire_create $net]
        }
        $w append $tw
        odb::dbNet_destroy $tmp
        incr n
      }
    }
  }
  puts "cover_pins: $n pin boxes covered"
}
