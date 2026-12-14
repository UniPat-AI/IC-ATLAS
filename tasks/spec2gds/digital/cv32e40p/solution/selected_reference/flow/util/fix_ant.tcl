# load a finished odb, repair remaining antenna violations, re-route, refill.
source /app/pdk/setup.tcl
set_thread_count 16
edb_read_libs
read_db /app/out/6_final.odb
read_sdc /app/constraint.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
remove_fillers
set drt_args [list -droute_end_iter 64 -output_drc /app/out/5_route_drc.rpt -verbose 1]
set it 0
while {[check_antennas] && $it < 5} {
  repair_antennas sky130_fd_sc_hd__diode_2 -iterations 3
  detailed_route {*}$drt_args
  incr it
}
check_antennas -report_file /app/out/antenna.rpt
filler_placement $::env(FILL_CELLS)
check_placement
write_db /app/out/6_final.odb
write_def /app/out/6_final.def
write_verilog /app/out/6_final.v
