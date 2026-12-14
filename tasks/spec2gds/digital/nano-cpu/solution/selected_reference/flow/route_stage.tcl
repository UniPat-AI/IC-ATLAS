source /app/pdk/setup.tcl
source /app/flow/settings.tcl
source /app/flow/cells.tcl
set out_dir $::env(NANO_OUT)
set_thread_count 4
edb_read_libs
read_db $out_dir/5_global.odb
read_sdc /app/constraint.sdc
create_clock -name core_clock -period $::env(NANO_FINAL_CLOCK_NS) [get_ports clk]
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_global_routing_layer_adjustment met1-met5 $::env(NANO_ADJUST)
set_propagated_clock [all_clocks]
set_dont_use $nano_dont_use
global_route -congestion_iterations 50
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 10 -ratio_margin 70
global_connect
check_placement -verbose
write_db $out_dir/5_global.odb
exec bash /app/tb/test_global.sh $out_dir
source /app/flow/finish.tcl
