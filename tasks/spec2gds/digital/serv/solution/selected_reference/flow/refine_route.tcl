# Reconnect the locally moved pins, then check the exact delivered database.
source /app/pdk/setup.tcl
set out_dir /app/out
if {[info exists ::env(EDB_OUT_DIR)]} { set out_dir $::env(EDB_OUT_DIR) }
set_thread_count 4
edb_read_libs
read_db $out_dir/5_changed_pins.odb
read_sdc /etc/ic_atlas/measure.sdc
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_propagated_clock [all_clocks]
global_connect
global_route -guide_file $out_dir/route.guide -congestion_iterations 50
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin 20
global_route -guide_file $out_dir/route.guide -congestion_iterations 50
detailed_route -output_drc $out_dir/route_drc.rpt -droute_end_iter 40
for {set pass 0} {$pass < 3} {incr pass} {
    if {[check_antennas] == 0} { break }
    repair_antennas sky130_fd_sc_hd__diode_2 -iterations 1 -ratio_margin 20 -diode_only
    detailed_route -output_drc $out_dir/route_drc.rpt -droute_end_iter 30
}
repair_pdn_vias -all
filler_placement $::env(FILL_CELLS)
global_connect
write_db $out_dir/6_final.odb
exec python3 /app/flow/finish.py > $out_dir/finish.log 2>@1
