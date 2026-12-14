source /app/pdk/setup.tcl
set_thread_count 4
edb_read_libs
read_db /app/out/6_final.odb
read_sdc /app/constraint.sdc
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_propagated_clock [all_clocks]
remove_fillers
replace_cell _1887_ sky130_fd_sc_hd__a21boi_1
replace_cell _2136_ sky130_fd_sc_hd__a21oi_1
detailed_placement
global_connect
detailed_route -output_drc /app/out/replace_drc.rpt -drc_report_iter_step 1 -droute_end_iter 30
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 1 -ratio_margin 20 -diode_only
detailed_route -output_drc /app/out/replace_drc.rpt -drc_report_iter_step 1 -droute_end_iter 30
filler_placement $::env(FILL_CELLS)
global_connect
write_db /app/out/6_final.odb
