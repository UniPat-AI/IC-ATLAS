source /app/pdk/setup.tcl
source /app/flow/settings.tcl
source /app/flow/cells.tcl
set out_dir $::env(NANO_OUT)
set_thread_count 2
edb_read_libs
read_db $out_dir/5_global.odb
read_sdc /app/constraint.sdc
create_clock -name core_clock -period $::env(NANO_FINAL_CLOCK_NS) [get_ports clk]
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_global_routing_layer_adjustment met1-met5 $::env(NANO_ADJUST)
set_propagated_clock [all_clocks]
set_dont_use $nano_dont_use
set_dont_use {sky130_fd_sc_hd__dlygate4sd3* sky130_fd_sc_hd__dlygate4sd2* sky130_fd_sc_hd__dlymetal6s6s*}
set block [ord::get_db_block]

proc register_clock_net {bank} {
    set expected [format {%s[0]} $bank]
    foreach inst [[ord::get_db_block] getInsts] {
        set q [$inst findITerm Q]
        set clk [$inst findITerm CLK]
        if {$q == "NULL" || $clk == "NULL"} { continue }
        set net [$q getNet]
        if {$net == "NULL"} { continue }
        set name [string map [list "\\" ""] [$net getName]]
        if {$name == $expected} { return [$clk getNet] }
    }
    error "Missing register clock bank $bank"
}

set opcode_clock [register_clock_net op]
set opcode_gate "NULL"
foreach pin [$opcode_clock getITerms] {
    if {[[$pin getMTerm] getName] == "GCLK"} { set opcode_gate [$pin getInst] }
}
if {$opcode_gate == "NULL"} { error "Opcode clock gate was not mapped" }
set root_net [[[$block findInst clkbuf_0_clk] findITerm X] getNet]
set gate_clk [$opcode_gate findITerm CLK]
disconnect_pin [[$gate_clk getNet] getName] [$opcode_gate getName]/CLK
connect_pin [$root_net getName] [$opcode_gate getName]/CLK
set flag_clock [register_clock_net flags]
for {set i 0} {$i < 3} {incr i} {
    insert_buffer -net [$flag_clock getName] -buffer_cell sky130_fd_sc_hd__clkbuf_1 -buffer_name flag_clock_delay_$i
}

estimate_parasitics -placement
repair_design -slew_margin 10 -cap_margin 10
repair_timing -setup -max_passes 20 -skip_buffering -skip_gate_cloning -skip_buffer_removal -skip_last_gasp
repair_timing -hold -hold_margin 0.10 -max_buffer_percent 30
detailed_placement
global_connect
global_route -congestion_iterations 50
estimate_parasitics -global_routing
repair_timing -hold -hold_margin 0.10 -max_buffer_percent 30
detailed_placement
global_route -congestion_iterations 50
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5 -ratio_margin 10
check_placement -verbose
write_db $out_dir/5_global.odb
exec bash /app/tb/test_global.sh $out_dir
