# Derive DEF / CDL / netlist from the final ODB for self-checks.
source /app/pdk/setup.tcl
set odb /app/out/6_final.odb
if {[info exists ::env(ODB)]} { set odb $::env(ODB) }
set d /app/out/chk
read_db $odb
write_def $d/final.def
write_verilog $d/final_nopwr.v
write_verilog -include_pwr_gnd $d/final_pwr.v
write_cdl -masters /app/pdk/cdl/sky130hd.cdl $d/final.cdl
