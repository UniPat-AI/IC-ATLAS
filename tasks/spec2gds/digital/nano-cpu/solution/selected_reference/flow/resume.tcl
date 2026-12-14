source /app/pdk/setup.tcl
source /app/flow/cells.tcl
set out_dir $::env(NANO_OUT)
set_thread_count 4
edb_read_libs
read_db $out_dir/5_global.odb
read_sdc /app/constraint.sdc
if {[info exists ::env(NANO_CLOCK_NS)]} {
    create_clock -name core_clock -period $::env(NANO_CLOCK_NS) [get_ports clk]
}
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_propagated_clock [all_clocks]
set_dont_use $nano_dont_use
source /app/flow/finish.tcl
