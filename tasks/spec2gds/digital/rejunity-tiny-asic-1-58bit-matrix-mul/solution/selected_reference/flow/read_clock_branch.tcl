# Give the registered output selector time to collect the gated row data.
set block [ord::get_db_block]
set pins {}
set xsum 0
set ysum 0
foreach port [$block getBTerms] {
    if {![string match {uo_out*} [$port getName]]} {continue}
    foreach pin [[$port getNet] getITerms] {
        if {[[$pin getMTerm] getIoType] ne "OUTPUT"} {continue}
        set inst [$pin getInst]
        if {![string match "sky130_fd_sc_hd__dfxtp_*" [[$inst getMaster] getName]]} {
            error "Output is not driven directly by a result register"
        }
        lappend pins [$inst findITerm CLK]
        lassign [$inst getLocation] x y
        incr xsum $x
        incr ysum $y
    }
}
if {[llength $pins] != 8} {error "Expected eight result clock pins"}
set clock_net [[lindex $pins 0] getNet]
set master [[ord::get_db] findMaster sky130_fd_sc_hd__clkbuf_4]
set read_stages 2
if {[info exists ::env(READ_STAGES)]} {set read_stages $::env(READ_STAGES)}
for {set index 0} {$index < $read_stages} {incr index} {
    set buffer [odb::dbInst_create $block $master "read_clkbuf_$index"]
    set buffered [odb::dbNet_create $block "read_clknet_$index"]
    $buffered setSigType CLOCK
    [$buffer findITerm A] connect $clock_net
    [$buffer findITerm X] connect $buffered
    $buffer setLocation [expr {$xsum / 8 + 5000*$index}] [expr {$ysum / 8}]
    $buffer setPlacementStatus PLACED
    set clock_net $buffered
}
foreach pin $pins {$pin connect $clock_net}
global_connect
detailed_placement
