# /app/flow/synth.tcl -- Yosys synthesis for axis_arb_mux on sky130hd.
# Run: yosys -c /app/flow/synth.tcl
# Env overrides: SYN_ABC_D (ABC delay target, ps), SYN_ABC_SCRIPT (speed|area:
# /app/flow/abc_<name>.script, default: yosys built-in), SYN_OUT (netlist path),
# SYN_SRC (RTL directory, default /app/src)

yosys -import
source /app/pdk/setup.tcl

set top axis_arb_mux
set lib [lindex $::env(LIB_FILES) 0]
set out [expr {[info exists ::env(SYN_OUT)] ? $::env(SYN_OUT) : "/app/out/1_synth.v"}]
set abc_d [expr {[info exists ::env(SYN_ABC_D)] ? $::env(SYN_ABC_D) : 600}]

set dont_use_args {}
foreach c $::env(DONT_USE_CELLS) { lappend dont_use_args -dont_use $c }

read_liberty -lib -ignore_miss_func $lib
set src [expr {[info exists ::env(SYN_SRC)] ? $::env(SYN_SRC) : "/app/src"}]
foreach f [lsort [glob $src/*.v]] { read_verilog -defer -sv $f }
# hand-placed logic primitives (axm_*) map one-to-one onto sky130hd cells
read_verilog -defer -overwrite /app/flow/axm_cells_sky130.v
hierarchy -check -top $top
synth -top $top -flatten -run :fine
opt -full
techmap
opt -fast
opt_clean -purge

# flops
dfflibmap -liberty $lib {*}$dont_use_args
opt

# combinational mapping (timing driven)
set constr [file rootname $out].abc.constr
set fh [open $constr w]
puts $fh "set_driving_cell $::env(ABC_DRIVER_CELL)"
puts $fh "set_load $::env(ABC_LOAD_IN_FF)"
close $fh
set abc_script [expr {[info exists ::env(SYN_ABC_SCRIPT)] ? $::env(SYN_ABC_SCRIPT) : ""}]
if {$abc_script ne ""} {
  abc -script /app/flow/abc_$abc_script.script -liberty $lib {*}$dont_use_args -constr $constr -D $abc_d
} else {
  abc -liberty $lib {*}$dont_use_args -constr $constr -D $abc_d
}
opt_clean -purge

# flattening leaves hierarchical aliases of port nets (e.g. a primitive's
# input wired to an output port); hide them so the port names win
yosys rename -hide w:*.*
opt_clean -purge

# constants: one tie cell per constant bit (no port shares a net)
setundef -zero
splitnets
hilomap -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
opt_clean -purge
insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
opt_clean -purge

check -assert
tee -o [file dirname $out]/synth_stat.txt stat -liberty $lib
write_verilog -noattr -noexpr -nohex -nodec $out
