source /app/pdk/setup.tcl
set out_dir $::env(NANO_OUT)
set_thread_count 4
edb_read_libs
read_db $out_dir/6_route.odb
read_sdc /app/constraint.sdc
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_propagated_clock [all_clocks]
remove_fillers
set_dont_use [concat $::env(DONT_USE_CELLS) sky130_fd_sc_hd__a21oi_2]
foreach inst [[ord::get_db_block] getInsts] {
    if {[[$inst getMaster] getName] == "sky130_fd_sc_hd__a21oi_2"} {
        replace_cell [$inst getName] sky130_fd_sc_hd__a21oi_1
    }
}
repair_antennas sky130_fd_sc_hd__diode_2 -diode_only -iterations 1 -ratio_margin 10
global_connect
check_placement -verbose
write_db $out_dir/6_antenna.odb
source /app/flow/finish.tcl
