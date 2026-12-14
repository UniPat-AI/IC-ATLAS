set block [ord::get_db_block]
set diode_master [[ord::get_db] findMaster sky130_fd_sc_hd__diode_2]
set gates {}
foreach inst [$block getInsts] {
    if {[string match "sky130_fd_sc_hd__dlclkp*" [[$inst getMaster] getName]]} {lappend gates $inst}
}
set index 0
foreach gate $gates {
    set diode [odb::dbInst_create $block $diode_master "gate_ant_$index"]
    incr index
    $diode setOrient [$gate getOrient]
    lassign [$gate getLocation] x y
    $diode setLocation $x $y
    $diode setPlacementStatus PLACED
    [$diode findITerm DIODE] connect [[$gate findITerm GATE] getNet]
}
global_connect
detailed_placement
