set inputs $::env(EDB_POWER_INPUTS)
read_lef $inputs/tech_lef.tlef
read_lef $inputs/cell_lef.lef
read_liberty $inputs/$::env(EDB_POWER_CORNER).lib
read_db $inputs/design.odb
read_sdc $inputs/measure.sdc
set_propagated_clock [all_clocks]
read_spef $inputs/grader_extract.spef
source [file dirname [info script]]/activity_power.tcl
set power [edb_activity_power $::env(EDB_ACTIVITY_VCD) $::env(EDB_ACTIVITY_SCOPE) $::env(EDB_POWER_OUTPUT)/power]
puts "IC_ATLAS_METRIC=power_mw=$power"
exit
