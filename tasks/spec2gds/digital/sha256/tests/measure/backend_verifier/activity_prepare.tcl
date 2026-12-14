set inputs $::env(EDB_POWER_INPUTS)
read_lef $inputs/tech_lef.tlef
read_lef $inputs/cell_lef.lef
read_liberty $inputs/$::env(EDB_POWER_CORNER).lib
read_db $inputs/design.odb
set block [[ord::get_db] getChip]
if {$block eq "NULL"} { error "ODB has no chip" }
if {[[$block getBlock] getName] ne $::env(EDB_POWER_TOP)} { error "ODB top mismatch" }
source $::env(EDB_POWER_HELPER)
write_functional_verilog $::env(EDB_POWER_OUTPUT)/derived.v [find_physical_only_masters]
puts "IC_ATLAS_ACTIVITY_NETLIST_DONE=1"
exit
