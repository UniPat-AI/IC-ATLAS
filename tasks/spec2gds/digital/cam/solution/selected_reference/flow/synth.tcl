# /app/flow/synth.tcl -- Yosys synthesis for cam on sky130hd.
#   yosys -c /app/flow/synth.tcl
source /app/pdk/setup.tcl

set out_dir   [expr {[info exists ::env(OUT_DIR)] ? $::env(OUT_DIR) : "/app/out"}]
set abc_delay [expr {[info exists ::env(ABC_DELAY)] ? $::env(ABC_DELAY) : 1500}]
set lib       [lindex $::env(LIB_FILES) 0]
file mkdir $out_dir

set dont_use {}
foreach c $::env(DONT_USE_CELLS) { lappend dont_use -dont_use $c }

yosys read_liberty -lib $lib
foreach f [glob /app/src/*.v] { yosys read_verilog -defer $f }
yosys hierarchy -check -top cam
yosys synth -top cam -flatten
yosys opt -purge

# Registers: enable flops -> sdfxtp (hold mux built into the cell), rest -> dfxtp.
yosys dfflegalize -cell {$_DFF_P_} 01 -cell {$_DFFE_PP_} 01
yosys techmap -map /app/flow/sdff_map.v
yosys dfflibmap -liberty $lib {*}$dont_use
yosys opt

# ABC constraints
set constr $out_dir/abc.constr
set fh [open $constr w]
puts $fh "set_driving_cell $::env(ABC_DRIVER_CELL)"
puts $fh "set_load $::env(ABC_LOAD_IN_FF)"
close $fh
yosys abc -liberty $lib {*}$dont_use -constr $constr -D $abc_delay
yosys opt_clean -purge

yosys setundef -zero
yosys splitnets
yosys opt_clean -purge
yosys hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
yosys insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
yosys check -assert
yosys tee -o $out_dir/synth_stat.txt stat -liberty $lib
yosys write_verilog -noattr -noexpr -nohex -nodec $out_dir/1_synth.v
