set block [ord::get_db_block]
proc protect_clock_pin {pin name} {
    set block [ord::get_db_block]
    set master [[ord::get_db] findMaster sky130_fd_sc_hd__diode_2]
    set diode [odb::dbInst_create $block $master $name]
    set sink [$pin getInst]
    $diode setOrient [$sink getOrient]
    lassign [$sink getLocation] x y
    $diode setLocation $x $y
    $diode setPlacementStatus PLACED
    [$diode findITerm DIODE] connect [$pin getNet]
}
set gates {}
foreach inst [$block getInsts] {
    if {[string match "sky130_fd_sc_hd__dlclkp*" [[$inst getMaster] getName]]} {lappend gates $inst}
}
set index 0
foreach gate $gates {
    if {[$gate getName] eq "input_gate"} {
        set original_clock [[$gate findITerm CLK] getNet]
        set original_enable [[$gate findITerm GATE] getNet]
        set groups [dict create]
        foreach sink [[[$gate findITerm GCLK] getNet] getITerms] {
            if {[[$sink getMTerm] getIoType] ne "INPUT"} {continue}
            set name [[[$sink getInst] findITerm Q] getNet]
            if {![regexp {activation_buffer\[([0-9]+)\]} [$name getName] unused bit]} {error "Unrecognized activation register"}
            dict lappend groups [expr {$bit / 8}] $sink
        }
        foreach group {0 1 2} {
            set sinks [dict get $groups $group]
            if {[llength $sinks] != 8} {error "Expected eight activation clock sinks"}
            if {$group == 0} {
                replace_cell [$gate getName] sky130_fd_sc_hd__dlclkp_4
                set branch $gate
                set buffered [[$gate findITerm GCLK] getNet]
            } else {
                set branch [odb::dbInst_create $block [[ord::get_db] findMaster sky130_fd_sc_hd__dlclkp_4] "input_gate_$group"]
                [$branch findITerm CLK] connect $original_clock
                [$branch findITerm GATE] connect $original_enable
                set buffered [odb::dbNet_create $block "activation_clk_$group"]
                $buffered setSigType CLOCK
                [$branch findITerm GCLK] connect $buffered
            }
            set xsum 0
            set ysum 0
            set pin_index 0
            foreach sink $sinks {
                $sink connect $buffered
                lassign [[$sink getInst] getLocation] x y
                incr xsum $x
                incr ysum $y
                protect_clock_pin $sink "input_clk_sink_ant_${group}_$pin_index"
                incr pin_index
            }
            $branch setLocation [expr {$xsum / 8}] [expr {$ysum / 8}]
            $branch setPlacementStatus PLACED
            if {$group != 0} {protect_clock_pin [$branch findITerm GATE] "input_enable_ant_$group"}
        }
        continue
    }
    if {[$gate getName] in {index_gate output_gate}} {
        replace_cell [$gate getName] sky130_fd_sc_hd__dlclkp_4
        continue
    }
    set clock_net [[$gate findITerm GCLK] getNet]
    set sinks {}
    set xsum 0
    set ysum 0
    foreach pin [$clock_net getITerms] {
        if {[[$pin getMTerm] getIoType] ne "INPUT"} {continue}
        lappend sinks $pin
        lassign [[$pin getInst] getLocation] x y
        incr xsum $x
        incr ysum $y
    }
    set count [llength $sinks]
    if {$count == 0} {continue}
    set strength [expr {$count > 20 ? 8 : 4}]
    set master [[ord::get_db] findMaster sky130_fd_sc_hd__clkbuf_$strength]
    set buffer [odb::dbInst_create $block $master "local_clkbuf_$index"]
    set buffered [odb::dbNet_create $block "local_clknet_$index"]
    incr index
    $buffered setSigType CLOCK
    [$buffer findITerm A] connect $clock_net
    [$buffer findITerm X] connect $buffered
    foreach sink $sinks {$sink connect $buffered}
    $buffer setLocation [expr {$xsum / $count}] [expr {$ysum / $count}]
    $buffer setPlacementStatus PLACED
    if {$count <= 20} {
        protect_clock_pin [$buffer findITerm A] "local_clk_input_ant_$index"
    }
    if {[$gate getName] eq "input_gate"} {
        set pin_index 0
        foreach sink $sinks {
            protect_clock_pin $sink "input_clk_sink_ant_$pin_index"
            incr pin_index
        }
    }
}
global_connect
detailed_placement
