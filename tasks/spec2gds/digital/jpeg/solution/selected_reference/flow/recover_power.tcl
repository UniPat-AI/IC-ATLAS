source /app/flow/compatible_cells.tcl
global_route -congestion_iterations 100 -allow_congestion
read_spef $input_dir/6_final.spef
set recovery_period 4.8
if {[info exists ::env(RECOVERY_PERIOD)]} { set recovery_period $::env(RECOVERY_PERIOD) }
create_clock -name core_clock -period $recovery_period [get_ports clk]
set_propagated_clock [all_clocks]
repair_timing -recover_power 100 -max_passes 20 -skip_buffer_removal -skip_buffering -skip_gate_cloning -skip_pin_swap
