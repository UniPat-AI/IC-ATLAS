# /app/flow/synth.tcl -- Yosys synthesis for sha1 on sky130hd.
# Run: yosys -c /app/flow/synth.tcl
# Env overrides: SYN_ABC_D (ABC delay target, ps), SYN_OUT (netlist path),
#                SYN_ABC_SCRIPT (abc script file, or "builtin"),
#                SYN_DEFINES (verilog defines, e.g. "SHA1_ADD_H=1").
yosys -import
source /app/pdk/setup.tcl
source /app/flow/dont_use.tcl

set flowdir /app/flow
set lib [lindex $::env(LIB_FILES) 0]
set out [expr {[info exists ::env(SYN_OUT)] ? $::env(SYN_OUT) : "$flowdir/res/sha1_syn.v"}]
set abc_d [expr {[info exists ::env(SYN_ABC_D)] ? $::env(SYN_ABC_D) : 1800}]
set abc_script [expr {[info exists ::env(SYN_ABC_SCRIPT)] ? $::env(SYN_ABC_SCRIPT) : "$flowdir/abc_speed.script"}]

set dont_use {}
foreach c $::env(DONT_USE_CELLS) { lappend dont_use -dont_use $c }

# Library cells instantiated directly in the RTL (ICG, scan flop) as blackboxes
read_liberty -lib -ignore_miss_dir -setattr blackbox $lib

set defs {}
if { [info exists ::env(SYN_DEFINES)] } {
  foreach d $::env(SYN_DEFINES) { lappend defs -D$d }
}
foreach f [lsort [glob /app/src/*.v]] { read_verilog -defer {*}$defs $f }
hierarchy -check -top sha1

synth -flatten -top sha1 -run :fine -extra-map $flowdir/lcu_kogge_stone.v
synth -top sha1 -run fine: -noabc -extra-map $flowdir/lcu_kogge_stone.v
opt -purge

dfflibmap -liberty $lib {*}$dont_use
opt

setundef -zero

set constr [file join [file dirname $out] abc.constr]
set fh [open $constr w]
puts $fh "set_driving_cell $::env(ABC_DRIVER_CELL)"
puts $fh "set_load $::env(ABC_LOAD_IN_FF)"
close $fh

if { $abc_script eq "builtin" } {
  abc -liberty $lib {*}$dont_use -constr $constr -D $abc_d
} else {
  # Expand the {D} delay-target placeholder (yosys does not substitute it in
  # script files).
  set fh [open $abc_script r]; set sc [read $fh]; close $fh
  set abc_script_x [file join [file dirname $out] [file tail $out].abc]
  set fh [open $abc_script_x w]; puts -nonewline $fh [string map [list "{D}" "-D $abc_d"] $sc]; close $fh
  abc -script $abc_script_x -liberty $lib {*}$dont_use -constr $constr
}

splitnets
opt_clean -purge
hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
opt_clean -purge

tee -o [file join [file dirname $out] synth_stat.txt] stat -liberty $lib
check -assert -mapped
write_verilog -noattr -noexpr -nohex -nodec $out
