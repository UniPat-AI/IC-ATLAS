source /app/pdk/setup.tcl
source /app/flow/settings.tcl
source /app/flow/cells.tcl
yosys -import
foreach lib $::env(LIB_FILES) { read_liberty -lib $lib }
if {[info exists ::env(NANO_RTL)]} {
    read_verilog $::env(NANO_RTL)
} else {
    read_verilog {*}[glob /app/src/*.v]
}
hierarchy -check -top Nano_cpu
if {[info exists ::env(NANO_CLOCKGATE)] && $::env(NANO_CLOCKGATE)} {
    synth -top Nano_cpu -flatten -noabc -run begin:fine
    opt -full
    techmap
    opt -fast
    clockgate -pos sky130_fd_sc_hd__dlclkp_1 GATE:CLK:GCLK -min_net_size 4
    synth -top Nano_cpu -noabc -run fine:
} else {
    synth -top Nano_cpu -flatten -noabc
}
set exclude_args {}
if {[info exists ::env(NANO_NATIVE_FA)] && $::env(NANO_NATIVE_FA)} {
    extract_fa -fa
    techmap -map $::env(ADDER_MAP_FILE)
    opt_clean
}
set dont_use $nano_dont_use
foreach cell $dont_use { lappend exclude_args -dont_use $cell }
dfflibmap {*}$exclude_args -liberty [lindex $::env(LIB_FILES) 0]
set abc_ps 15000
if {[info exists ::env(NANO_ABC_PS)]} { set abc_ps $::env(NANO_ABC_PS) }
set abc_args {}
if {[info exists ::env(NANO_ABC_CONSTR)] && $::env(NANO_ABC_CONSTR)} {
    set abc_dir /app/out
    if {[info exists ::env(NANO_OUT)]} { set abc_dir $::env(NANO_OUT) }
    set abc_constraints $abc_dir/abc.constr
    set abc_file [open $abc_constraints w]
    puts $abc_file "set_driving_cell $::env(ABC_DRIVER_CELL)"
    puts $abc_file "set_load $::env(ABC_LOAD_IN_FF)"
    close $abc_file
    lappend abc_args -constr $abc_constraints
}
abc {*}$exclude_args -liberty [lindex $::env(LIB_FILES) 0] -D $abc_ps {*}$abc_args
setundef -zero
hilomap -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
splitnets
clean
check
stat -liberty [lindex $::env(LIB_FILES) 0]
set out_dir /app/out
if {[info exists ::env(NANO_OUT)]} { set out_dir $::env(NANO_OUT) }
write_verilog -noattr -noexpr -nohex -nodec $out_dir/1_synth.v
