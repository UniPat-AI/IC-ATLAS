source /app/pdk/setup.tcl
set_thread_count 4
set out_dir $::env(EDB_OUT_DIR)
file mkdir $out_dir
edb_read_libs
read_db $::env(EDB_BASE_OUT)/3_place.odb
read_sdc /app/constraint.sdc
source /app/pdk/setRC.tcl
set_dont_use $::env(DONT_USE_CELLS)
set_dont_use {sky130_fd_sc_hd__a21oi_2 sky130_fd_sc_hd__a21oi_4 sky130_fd_sc_hd__a21boi_2 sky130_fd_sc_hd__a21boi_4 sky130_fd_sc_hd__a211oi_2 sky130_fd_sc_hd__a211oi_4}
clock_tree_synthesis -buf_list $::env(EDB_CLOCK_BUFS) -root_buf $::env(EDB_CLOCK_ROOT) -sink_clustering_enable -sink_clustering_max_diameter $::env(EDB_CTS_DIAMETER) -sink_clustering_size $::env(EDB_CTS_SIZE)
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_timing -setup -max_passes 5
repair_timing -hold -hold_margin $::env(EDB_HOLD_MARGIN) -allow_setup_violations -max_buffer_percent 30
detailed_placement
global_connect
write_db $out_dir/4_cts.odb
report_design_area
report_worst_slack -max
report_worst_slack -min
report_checks -path_delay max -format full_clock_expanded > $out_dir/cts_setup.rpt
