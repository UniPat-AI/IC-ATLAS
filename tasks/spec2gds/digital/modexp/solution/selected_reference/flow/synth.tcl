# /app/flow/synth.tcl -- Yosys synthesis of montprod to sky130hd.
#   yosys -c /app/flow/synth.tcl
# Env knobs: SYNTH_ABC_D (ps delay target, default 2500), SYNTH_OUT (netlist path)
yosys -import
source /app/pdk/setup.tcl
source /app/flow/cells.tcl

set lib   [lindex $::env(LIB_FILES) 0]
set abc_d [expr {[info exists ::env(SYNTH_ABC_D)] ? $::env(SYNTH_ABC_D) : 2500}]
set out   [expr {[info exists ::env(SYNTH_OUT)] ? $::env(SYNTH_OUT) : "/app/out/1_synth.v"}]

set dont_use {}
foreach c [concat $::env(DONT_USE_CELLS) $::env(LVS_BAD_CELLS)] { lappend dont_use -dont_use $c }

read_liberty -lib -ignore_miss_dir -setattr blackbox $lib
set lcu [expr {[info exists ::env(SYNTH_LCU)] ? $::env(SYNTH_LCU) : "none"}]
set src [expr {[info exists ::env(SYNTH_SRC)] ? $::env(SYNTH_SRC) : "/app/src"}]
foreach f [glob -nocomplain $src/*.v $src/*.sv] { read_verilog -defer -sv $f }
hierarchy -check -top montprod
techmap -map /app/flow/icg_map.v
synth -top montprod -flatten -run :fine
if {[info exists ::env(SYNTH_FA)] && $::env(SYNTH_FA)} {
  extract_fa
  techmap -map $::env(ADDER_MAP_FILE)
}
if {$lcu ne "none"} {
  techmap -map +/techmap.v -map +/choices/$lcu.v
} else {
  techmap
}
opt -fast -purge
dfflegalize -cell {$_DFF_P_} 01 -cell {$_DFF_PN0_} 01 -cell {$_DFF_PN1_} 01 -cell {$_DLATCH_P_} x
techmap -map $::env(LATCH_MAP_FILE)
dfflibmap -liberty $lib {*}$dont_use
opt -purge
set cf [open [file join [file dirname $out] abc.constr] w]
puts $cf "set_driving_cell $::env(ABC_DRIVER_CELL)"
puts $cf "set_load $::env(ABC_LOAD_IN_FF)"
close $cf
set abc_script [file join [file dirname $out] synth.abc]
set af [open $abc_script w]
puts $af "strash\ndch -f\nmap -D $abc_d\nbuffer\nupsize -D $abc_d\ndnsize -D $abc_d\nstime -p"
close $af
abc -script $abc_script -liberty $lib {*}$dont_use -constr [file join [file dirname $out] abc.constr]
opt_clean -purge
hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
setundef -zero
insbuf -buf sky130_fd_sc_hd__buf_1 A X
opt_clean -purge
check -assert
tee -o [file join [file dirname $out] synth_stat.txt] stat -liberty $lib
write_verilog -noattr -noexpr -nohex -nodec $out
