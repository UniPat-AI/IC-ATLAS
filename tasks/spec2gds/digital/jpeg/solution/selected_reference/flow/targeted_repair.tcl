source /app/pdk/setup.tcl
set result $::env(RESULT_DIR)
set input_dir $::env(INPUT_DIR)
file mkdir $result
set_thread_count 4
edb_read_lefs
edb_read_libs
read_db $input_dir/6_final.odb
remove_fillers
read_sdc /etc/ic_atlas/measure.sdc
source $::env(PLATFORM_DIR)/setRC.tcl
set_propagated_clock [all_clocks]
set_dont_use $::env(DONT_USE_CELLS)
source $::env(PLATFORM_DIR)/fastroute.tcl
if {[info exists ::env(ECO_FIXES)]} { source $::env(ECO_FIXES) }
set report [open $input_dir/antenna.rpt r]
set violations [read $report]
close $report
set bad_nets {}
foreach {full name} [regexp -all -inline -line {^Net: (.*)$} $violations] {
    dict set bad_nets [string map {\\ {}} $name] 1
}
set remove {}
foreach net [[ord::get_db_block] getNets] {
    if {[dict exists $bad_nets [string map {\\ {}} [$net getName]]]} {
        foreach term [$net getITerms] {
            set inst [$term getInst]
            if {[string match sky130_fd_sc_hd__diode_* [[$inst getMaster] getName]]} {
                lappend remove [$inst getName]
            }
        }
    }
}
foreach name [lsort -unique $remove] { delete_instance $name }
puts "Removed [llength [lsort -unique $remove]] diodes for replacement on violating nets"
detailed_placement
repair_antennas sky130_fd_sc_hd__diode_2 -diode_only -iterations 1 -ratio_margin 50
global_connect
write_db $result/5_global.odb
source /app/flow/finish.tcl
source /app/flow/finalize.tcl
