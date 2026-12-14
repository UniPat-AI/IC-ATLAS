source /app/pdk/setup.tcl
set_thread_count 4
edb_read_libs
read_db /app/out/6_final.odb
read_sdc /app/constraint.sdc
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_propagated_clock [all_clocks]
remove_fillers
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin 30 -diode_only
detailed_placement
global_connect
detailed_route -output_drc /app/out/repair_drc.rpt -drc_report_iter_step 1 -droute_end_iter 30
filler_placement $::env(FILL_CELLS)
global_connect
check_placement -verbose
check_antennas -report_file /app/out/antenna.rpt
check_power_grid -net VDD
check_power_grid -net VSS
write_db /app/out/6_final.odb
