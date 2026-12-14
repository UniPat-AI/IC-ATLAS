source /app/pdk/setup.tcl
set out_dir $::env(NANO_OUT)
set_thread_count 4
edb_read_libs
read_db $out_dir/6_signal_source.odb
read_sdc /app/constraint.sdc
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_propagated_clock [all_clocks]
set_dont_use [concat $::env(DONT_USE_CELLS) sky130_fd_sc_hd__a21oi_2]
remove_fillers
replace_cell _5042_ sky130_fd_sc_hd__o21ai_1
detailed_placement
global_connect
set_nets_to_route [list _2979_ {reg_data[12]}]
global_route -congestion_iterations 50
write_db $out_dir/6_signal_global.odb
source /app/flow/finish.tcl
