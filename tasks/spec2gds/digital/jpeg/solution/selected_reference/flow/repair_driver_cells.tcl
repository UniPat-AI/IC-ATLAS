set report [open $input_dir/drv.rpt r]
set drivers {}
set access_pins {}
set block [ord::get_db_block]
while {[gets $report line] >= 0} {
    if {![regexp {^([^ ]+)/([^ ]+) +[0-9.]+ +[0-9.]+ +-[0-9.]+ \(VIOLATED\)} $line -> name pin]} { continue }
    set inst [$block findInst $name]
    if {$inst == "NULL"} { continue }
    set term [$inst findITerm $pin]
    foreach terminal [[$term getNet] getITerms] {
        if {[$terminal getIoType] == "OUTPUT"} { dict set drivers [[$terminal getInst] getName] 1 }
    }
}
close $report
if {[file exists $input_dir/final_route_drc.rpt]} {
    set report [open $input_dir/final_route_drc.rpt r]
    set marker {}
    set marker_nets {}
    while {[gets $report line] >= 0} {
        if {[regexp {^violation type: (.*)$} $line -> marker]} { set marker_nets {} }
        foreach {match name} [regexp -all -inline {net:([^ ]+)} $line] {
            set net [$block findNet [string trim $name]]
            if {$net == "NULL" || [$net isSpecial]} { continue }
            lappend marker_nets $net
            if {$marker eq "NS Metal"} { continue }
            foreach term [$net getITerms] {
                if {[$term getIoType] == "OUTPUT"} { dict set drivers [[$term getInst] getName] 1 }
            }
        }
        if {$marker eq "NS Metal" &&
            [regexp {bbox = \(([0-9.]+), ([0-9.]+)\) - \(([0-9.]+), ([0-9.]+)\)} $line -> x0 y0 x1 y1]} {
            set scale [$block getDbUnitsPerMicron]
            set x [expr {($x0+$x1)*0.5*$scale}]
            set y [expr {($y0+$y1)*0.5*$scale}]
            set found 0
            # A narrow-metal access marker can belong to an input pin.
            foreach net $marker_nets {
                foreach term [$net getITerms] {
                    set inst [$term getInst]
                    set box [$inst getBBox]
                    if {$x >= [$box xMin] && $x <= [$box xMax] &&
                        $y >= [$box yMin] && $y <= [$box yMax]} {
                        dict set drivers [$inst getName] 1
                        if {[$term getIoType] == "INPUT"} {
                            dict set access_pins [$inst getName] [[$term getMTerm] getName]
                        }
                        set found 1
                    }
                }
            }
            if {!$found} {
                foreach net $marker_nets {
                    foreach term [$net getITerms] {
                        if {[$term getIoType] == "OUTPUT"} { dict set drivers [[$term getInst] getName] 1 }
                    }
                }
            }
        }
    }
    close $report
}
set driver_buffer_serial 0
foreach name [dict keys $drivers] {
    set inst [$block findInst $name]
    set old [[$inst getMaster] getName]
    if {$old eq "sky130_fd_sc_hd__fah_1" && [dict exists $access_pins $name]} {
        set connections {}
        foreach term [$inst getITerms] {
            set pin [[$term getMTerm] getName]
            if {$pin eq "CI"} { set pin CIN }
            dict set connections $pin [$term getNet]
        }
        set orientation [$inst getOrient]
        lassign [$inst getLocation] x y
        odb::dbInst_destroy $inst
        set replacement [odb::dbInst_create $block \
            [odb::dbDatabase_findMaster [ord::get_db] sky130_fd_sc_hd__fa_2] $name]
        $replacement setOrient $orientation
        $replacement setLocation $x $y
        $replacement setPlacementStatus PLACED
        odb::dbBoolProperty_create $replacement edb_avoid_fah true
        dict for {pin net} $connections {
            if {$net != "NULL"} { [$replacement findITerm $pin] connect $net }
        }
        puts "Replacing $name with fa_2 to change its narrow-metal pin-access geometry"
        continue
    }
    if {![regexp {^(.*)_([0-9]+)$} $old -> base size]} { error "Cannot resize $old" }
    set replacement {}
    foreach drive {1 2 4 6 8 12 16 24 32} {
        if {$drive <= $size || "${base}_$drive" in $incompatible_cells} { continue }
        if {[odb::dbDatabase_findMaster [ord::get_db] ${base}_$drive] != "NULL"} {
            set replacement ${base}_$drive
            break
        }
    }
    if {$replacement != {}} {
        puts "Upsizing $name: $old -> $replacement"
        replace_cell $name $replacement
    } else {
        lassign [$inst getLocation] x y
        set scale [$block getDbUnitsPerMicron]
        set location [list [expr {double($x+[[$inst getMaster] getWidth])/$scale}] [expr {double($y)/$scale}]]
        foreach term [$inst getITerms] {
            if {[$term getIoType] == "OUTPUT"} {
                puts "Buffering $name beside the driver at $location"
                while {[$block findInst edb_driver_buf_$driver_buffer_serial] != "NULL" ||
                       [$block findNet edb_driver_net_$driver_buffer_serial] != "NULL"} {
                    incr driver_buffer_serial
                }
                insert_buffer -buffer_cell sky130_fd_sc_hd__buf_8 -net [[$term getNet] getName] -location $location \
                    -buffer_name edb_driver_buf_$driver_buffer_serial -net_name edb_driver_net_$driver_buffer_serial
                incr driver_buffer_serial
            }
        }
    }
}
