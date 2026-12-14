# /app/flow/synth.tcl — Yosys synthesis of gcd to sky130hd.
# Run: yosys -c /app/flow/synth.tcl
# Env knobs (optional): SYN_PERIOD_PS (ABC delay target), SYN_OUT (netlist path),
#   SYN_SRC (RTL file list), SYN_DEFS (Verilog defines),
#   SYN_ABC (script name in flow/abc, default map; empty = yosys default), SYN_DONT (extra cells to avoid in mapping)

source /app/pdk/setup.tcl

set lib      [lindex $::env(LIB_FILES) 0]
set period   [expr {[info exists ::env(SYN_PERIOD_PS)] ? $::env(SYN_PERIOD_PS) : 1500}]
set out      [expr {[info exists ::env(SYN_OUT)] ? $::env(SYN_OUT) : "/app/out/1_synth.v"}]
file mkdir [file dirname $out]

source /app/flow/dont_use.tcl
set dont_use {}
foreach c [concat $::env(DONT_USE_CELLS) $::lvs_bad_cells] { lappend dont_use -dont_use $c }

yosys read_liberty -lib -ignore_miss_dir -setattr blackbox $lib
set srcs [expr {[info exists ::env(SYN_SRC)] ? $::env(SYN_SRC) : [lsort [glob /app/src/*.v]]}]
set defs {}
if {[info exists ::env(SYN_DEFS)]} { foreach d $::env(SYN_DEFS) { lappend defs -D$d } }
foreach f $srcs { yosys read_verilog -defer {*}$defs $f }
yosys hierarchy -check -top gcd
# g_* leaf gates map 1:1 to library cells; ABC only sees the remaining control
yosys techmap -map /app/flow/gates_map.v
yosys synth -flatten -top gcd
yosys opt -purge

# flops first, then timing-driven ABC mapping of the combinational logic
yosys dfflibmap -liberty $lib {*}$dont_use
yosys opt
set abc_script [expr {[info exists ::env(SYN_ABC)] ? $::env(SYN_ABC) : "map"}]
set abc_opts {}
if {$abc_script ne ""} { lappend abc_opts -script /app/flow/abc/$abc_script.script }
if {[info exists ::env(SYN_DONT)]} { foreach c $::env(SYN_DONT) { lappend dont_use -dont_use sky130_fd_sc_hd__$c } }
set ::env(ABC_CONSTR) [file rootname $out].constr
set fh [open $::env(ABC_CONSTR) w]
puts $fh "set_driving_cell sky130_fd_sc_hd__buf_2"
puts $fh "set_load 8"
close $fh
yosys abc -D $period -constr $::env(ABC_CONSTR) -liberty $lib {*}$dont_use {*}$abc_opts
yosys opt_clean -purge

yosys setundef -zero
yosys splitnets
yosys hilomap -singleton \
  -hicell {*}$::env(TIEHI_CELL_AND_PORT) \
  -locell {*}$::env(TIELO_CELL_AND_PORT)
yosys insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
yosys opt_clean -purge
yosys check -assert
yosys tee -o [file rootname $out].stat stat -liberty $lib
yosys write_verilog -noattr -noexpr -nohex -nodec $out
