source /app/pdk/setup.tcl
set out_dir /app/out
if {[info exists ::env(NANO_OUT)]} { set out_dir $::env(NANO_OUT) }
edb_read_libs
read_db $out_dir/6_final.odb
source /app/pdk/setRC.tcl
check_placement -verbose
if {![design_is_routed -verbose]} { error "Incomplete detailed routing" }
global_connect
# Extraction orders wires and drops router RECT patches. Save that representation
# before repairing minimum-area islands with persistent wire segments.
extract_parasitics -ext_model_file /app/pdk/rcx_patterns.rules
write_db $out_dir/6_final.odb
write_def $out_dir/6_final.def
write_cdl -include_fillers -masters /app/pdk/cdl/sky130hd.cdl $out_dir/6_final.cdl
