# Strengthen the critical function-bit flop and legalize its nearest neighbor.
source /app/pdk/setup.tcl
set out_dir /app/out
set target_sdc /app/constraint.sdc
if {[info exists ::env(EDB_OUT_DIR)]} { set out_dir $::env(EDB_OUT_DIR) }
if {[info exists ::env(EDB_SDC)]} { set target_sdc $::env(EDB_SDC) }
set_thread_count 4
edb_read_libs
read_db $out_dir/6_final.odb
read_sdc $target_sdc
source /app/pdk/setRC.tcl
set_propagated_clock [all_clocks]
read_spef $out_dir/6_final.spef
remove_fillers
set critical [[ord::get_db_block] findInst _2794_]
if {$critical eq "NULL" || [[$critical getMaster] getName] ne "sky130_fd_sc_hd__dfxtp_1"} {
    error "Critical function-bit flop differs from the synthesized implementation"
}
if {[[[$critical findITerm Q] getNet] getName] ne {f\[2\]}} {
    error "Critical function-bit flop has unexpected connectivity"
}
set block [ord::get_db_block]
array set status {}
foreach instance [$block getInsts] {
    set status([$instance getName]) [$instance getPlacementStatus]
    $instance setPlacementStatus LOCKED
}
replace_cell _2794_ sky130_fd_sc_hd__dfxtp_2
[$block findInst _1544_] setPlacementStatus PLACED
detailed_placement -max_displacement {10 10}
check_placement -verbose
foreach instance [$block getInsts] {
    $instance setPlacementStatus $status([$instance getName])
}
write_db $out_dir/5_sized.odb
exec /OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad -python /app/flow/changed_pins.py \
    $out_dir/6_final.odb $out_dir/5_sized.odb --output $out_dir/5_changed_pins.odb \
    > $out_dir/changed_pins.log 2>@1
exec /OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad -exit \
    /app/flow/refine_route.tcl > $out_dir/refine_route.log 2>@1
