source /app/pdk/setup.tcl
set out_dir $::env(NANO_OUT)
set_thread_count 4
edb_read_libs
read_db $out_dir/6_open_source.odb
read_sdc /app/constraint.sdc
source /app/pdk/setRC.tcl
source /app/pdk/fastroute.tcl
set_propagated_clock [all_clocks]
set_dont_use [concat $::env(DONT_USE_CELLS) sky130_fd_sc_hd__a21oi_2]
remove_fillers
set repair_nets {}
set inst [[ord::get_db_block] findInst _3275_]
foreach pin [$inst getITerms] {
    set net [$pin getNet]
    if {$net != "NULL" && [$net getSigType] == "SIGNAL"} {
        lappend repair_nets [$net getName]
        set wire [$net getWire]
        if {$wire != "NULL"} { odb::dbWire_destroy $wire }
    }
}
puts "REPAIR_NETS $repair_nets"
set_nets_to_route $repair_nets
global_route -congestion_iterations 50
write_db $out_dir/6_open_global.odb
source /app/flow/finish.tcl
